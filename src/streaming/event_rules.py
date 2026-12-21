"""Pure validation and window-metric rules shared by the PyFlink job and tests.

Keeping these functions free of ``pyflink`` imports lets the host unit suite
exercise the exact validation and aggregation semantics that run in Flink.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

PRODUCT_VERSION = "1.0.0"
SOURCE_LABEL = "historical_source_replay"
ENGINE_STATUS = "live_flink"
DELIVERY_GUARANTEE = "at_least_once_kafka_sink"
LATE_DATA_POLICY = (
    "60s bounded out-of-orderness; 120s allowed lateness; expired events "
    "are emitted to traffic.events.late and not counted back into this row"
)
REQUIRED_FIELDS = ("event_id", "road_id", "source_label", "event_time", "traffic_count")


def parse_event_time(value: object) -> datetime:
    """Parse an ISO-8601 timestamp that must include a UTC offset."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("event_time must be a non-empty string")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("event_time must include a UTC offset")
    return parsed.astimezone(timezone.utc)


def validate_event(raw: str) -> dict:
    """Validate one raw JSON payload.

    Returns a dictionary with ``valid``, ``raw``, ``event`` (or ``None``),
    ``event_time_ms`` (or ``None``), and a diagnostic ``error`` for rejected
    payloads. Missing fields, malformed JSON, missing timezone offsets,
    non-integer or negative traffic counts are all rejected without raising.
    """
    try:
        event = json.loads(raw)
        if not isinstance(event, dict):
            raise ValueError("event must be a JSON object")
        for field in REQUIRED_FIELDS:
            if field not in event:
                raise ValueError(f"missing required field: {field}")
        for field in ("event_id", "road_id", "source_label"):
            if not isinstance(event[field], str) or not event[field].strip():
                raise ValueError(f"{field} must be a non-blank string")
        if event["source_label"] != SOURCE_LABEL:
            raise ValueError("unexpected source_label")
        parsed = parse_event_time(event["event_time"])
        count = event["traffic_count"]
        if isinstance(count, bool) or not isinstance(count, int):
            raise ValueError("traffic_count must be an integer")
        if count < 0:
            raise ValueError("traffic_count must be nonnegative")
        return {
            "valid": True,
            "raw": raw,
            "event": event,
            "event_time_ms": int(parsed.timestamp() * 1000),
            "error": None,
        }
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return {
            "valid": False,
            "raw": raw,
            "event": None,
            "event_time_ms": None,
            "error": f"{type(exc).__name__}: {exc}",
        }


def extract_event_time_ms(raw: str) -> int:
    """Return the event-time timestamp in epoch milliseconds."""
    event = json.loads(raw)
    return int(parse_event_time(event["event_time"]).timestamp() * 1000)


def utc_from_ms(timestamp_ms: int) -> str:
    """Format epoch milliseconds as an ISO-8601 UTC string."""
    return (
        datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )


def aggregate_window(
    road_id: str,
    window_start_ms: int,
    window_end_ms: int,
    rows: list[dict],
    watermark_ms: int,
) -> dict:
    """Build one contract-shaped five-minute window metric row."""
    return {
        "road_id": road_id,
        "window_start_utc": utc_from_ms(window_start_ms),
        "window_end_utc": utc_from_ms(window_end_ms),
        "event_count": len(rows),
        "traffic_count_total": sum(int(row["traffic_count"]) for row in rows),
        "late_event_count": None,
        "late_data_policy": LATE_DATA_POLICY,
        "source_label": SOURCE_LABEL,
        "watermark_ms": int(watermark_ms),
        "engine_status": ENGINE_STATUS,
        "product_version": PRODUCT_VERSION,
        "delivery_guarantee": DELIVERY_GUARANTEE,
    }
