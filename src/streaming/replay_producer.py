#!/usr/bin/env python3
"""Replay genuine Silver UCI traffic observations into Kafka.

Source: the accepted, typed rows stored in HDFS at ``/silver/uci_traffic_clean``.
The Parquet directory is exported read-only through the running NameNode
container, ordered deterministically by ``(event_time_utc, road_id)``, and each
selected row becomes one ``historical_source_replay`` event with its original
event timestamp preserved.

``event_id`` is deterministic: ``uci-silver-`` plus the first 20 hex characters
of ``SHA-256(road_id + "|" + event_time_utc)``. The Silver batch guarantees one
accepted row per road and UTC hour, so this key is stable and unique.

Separately labelled test injections cover duplicate, out-of-order, expired-late,
malformed JSON, missing field, invalid timestamp, and invalid numeric traffic
counts. They set ``is_injected_test_record=true`` and never count as genuine
source events.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from kafka import KafkaProducer
from kafka.admin import KafkaAdminClient, NewTopic
from kafka.errors import TopicAlreadyExistsError

from src.streaming.event_rules import SOURCE_LABEL, parse_event_time
from src.streaming.hdfs_io import export_hdfs_dir

LOGGER = logging.getLogger("sctp.streaming.replay_producer")

SILVER_COLUMNS = (
    "holiday",
    "temp",
    "rain_1h",
    "snow_1h",
    "clouds_all",
    "weather_main",
    "weather_description",
    "date_time",
    "event_time_utc",
    "traffic_volume",
    "traffic_volume_value",
    "temperature_kelvin",
    "rain_1h_mm",
    "snow_1h_mm",
    "cloud_cover_pct",
    "road_id",
    "road_name",
    "district",
    "source_id",
    "source_timezone",
    "traffic_unit",
    "direction",
)

REQUIRED_SILVER_COLUMNS = {
    "date_time", "event_time_utc", "traffic_volume_value", "road_id",
    "road_name", "district", "source_id", "source_timezone", "traffic_unit",
    "direction", "weather_main", "temperature_kelvin",
}


def utc_now() -> str:
    """Return the current UTC timestamp as ISO-8601."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def derive_event_id(road_id: str, event_time_utc: str) -> str:
    """Derive a stable event id from the Silver natural key."""
    digest = hashlib.sha256(f"{road_id}|{event_time_utc}".encode("utf-8")).hexdigest()
    return f"uci-silver-{digest[:20]}"


def _format_utc(value: datetime) -> str:
    """Format a timezone-aware UTC datetime with a trailing Z."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def load_events_from_parquet(
    dataset_dir: Path,
    limit: int,
    start_offset: int = 0,
    hdfs_path: str = "/silver/uci_traffic_clean",
    replayed_at_utc: str | None = None,
) -> tuple[list[dict], dict]:
    """Load a deterministic slice of genuine events from exported Silver Parquet.

    Returns the event list and source metadata. ``start_offset`` is zero-based
    in the global ordering by ``(event_time_utc, road_id)``.
    """
    import pyarrow.dataset as ds

    dataset_dir = Path(dataset_dir)
    parquet_files = sorted(dataset_dir.rglob("*.parquet"))
    if not parquet_files:
        raise FileNotFoundError(f"No Parquet files found under {dataset_dir}")
    dataset = ds.dataset(str(dataset_dir), format="parquet", partitioning="hive")
    available = set(dataset.schema.names)
    missing = sorted(REQUIRED_SILVER_COLUMNS - available)
    if missing:
        raise ValueError(f"Silver dataset is missing required columns: {missing}")
    columns = [name for name in SILVER_COLUMNS if name in available]
    table = dataset.to_table(columns=columns)
    table = table.sort_by([("event_time_utc", "ascending"), ("road_id", "ascending")])
    total_source_rows = table.num_rows
    if start_offset < 0 or start_offset >= total_source_rows:
        raise ValueError(
            f"start_offset {start_offset} is outside [0, {total_source_rows - 1}]"
        )
    selected = table.slice(start_offset, limit).to_pylist()
    if len(selected) < limit:
        raise ValueError(
            f"Requested {limit:,} events from offset {start_offset:,} but only "
            f"{len(selected):,} Silver rows remain (total {total_source_rows:,})"
        )

    replay_ts = replayed_at_utc or utc_now()
    events: list[dict] = []
    seen_ids: set[str] = set()
    for index, row in enumerate(selected):
        event_dt = row["event_time_utc"]
        if not isinstance(event_dt, datetime):
            raise ValueError(f"Unexpected event_time_utc value: {event_dt!r}")
        if event_dt.tzinfo is None:
            event_dt = event_dt.replace(tzinfo=timezone.utc)
        event_time = _format_utc(event_dt)
        road_id = str(row["road_id"])
        event_id = derive_event_id(road_id, event_time)
        if event_id in seen_ids:
            raise ValueError(f"Duplicate derived event_id: {event_id}")
        seen_ids.add(event_id)
        traffic_count = row["traffic_volume_value"]
        if isinstance(traffic_count, bool) or not isinstance(traffic_count, int):
            raise ValueError(f"traffic_volume_value is not an int: {traffic_count!r}")
        direction = row.get("direction")
        events.append(
            {
                "event_id": event_id,
                "event_time": event_time,
                "source_id": str(row.get("source_id") or "uci_metro_traffic"),
                "source_type": "historical_silver_parquet",
                "source_hdfs_path": hdfs_path,
                "source_partition": f"direction={direction}" if direction else None,
                "source_offset": start_offset + index,
                "road_id": road_id,
                "road_name": str(row["road_name"]),
                "district": str(row["district"]),
                "direction": direction,
                "traffic_count": int(traffic_count),
                "traffic_unit": str(row["traffic_unit"]),
                "holiday": row.get("holiday"),
                "weather_main": row.get("weather_main"),
                "weather_description": row.get("weather_description"),
                "temperature_kelvin": row.get("temperature_kelvin"),
                "rain_1h_mm": row.get("rain_1h_mm"),
                "snow_1h_mm": row.get("snow_1h_mm"),
                "cloud_cover_pct": row.get("cloud_cover_pct"),
                "source_timestamp": str(row["date_time"]),
                "source_timezone": str(row["source_timezone"]),
                "source_label": SOURCE_LABEL,
                "is_injected_test_record": False,
                "replayed_at_utc": replay_ts,
            }
        )
    metadata = {
        "source_hdfs_path": hdfs_path,
        "source_dataset_dir": str(dataset_dir),
        "source_parquet_files": len(parquet_files),
        "source_total_rows": total_source_rows,
        "source_columns": columns,
        "start_offset": start_offset,
        "limit": limit,
        "event_time_range": [events[0]["event_time"], events[-1]["event_time"]],
    }
    return events, metadata


def build_test_cases(events: list[dict]) -> list[dict]:
    """Build labelled edge cases derived from genuine replayed observations.

    The main replay sends the genuine events, injecting the out-of-order case
    between the last two genuine events so that a later event advances the
    watermark and closes its window. The remaining cases follow the replay.
    """
    if len(events) < 2:
        raise ValueError("At least two genuine events are required to build test cases")

    duplicate = dict(events[-1])
    duplicate["is_injected_test_record"] = True
    duplicate["test_case"] = "duplicate_event_id"
    duplicate["source_event_id"] = events[-1]["event_id"]

    base = events[-2]
    base_time = parse_event_time(base["event_time"])
    out_of_order = dict(base)
    out_of_order["event_id"] = "injected-out-of-order-000001"
    out_of_order["source_event_id"] = base["event_id"]
    out_of_order["event_time"] = _format_utc(base_time - timedelta(seconds=30))
    out_of_order["is_injected_test_record"] = True
    out_of_order["test_case"] = "out_of_order_within_watermark"

    first = events[0]
    first_time = parse_event_time(first["event_time"])
    late = dict(first)
    late["event_id"] = "injected-late-event-000001"
    late["source_event_id"] = first["event_id"]
    late["event_time"] = _format_utc(first_time - timedelta(days=2))
    late["is_injected_test_record"] = True
    late["test_case"] = "expired_late_event"

    common = {
        "road_id": "I94-WB",
        "source_label": SOURCE_LABEL,
        "source_type": "injected_test_record",
        "is_injected_test_record": True,
    }
    missing_field = {
        **common,
        "event_id": "injected-missing-required-field",
        "event_time": first["event_time"],
        "test_case": "missing_required_field_traffic_count",
    }
    invalid_timestamp = {
        **common,
        "event_id": "injected-invalid-timestamp",
        "event_time": "not-a-timestamp",
        "traffic_count": 10,
        "test_case": "invalid_timestamp",
    }
    invalid_numeric_negative = {
        **common,
        "event_id": "injected-invalid-numeric-negative",
        "event_time": first["event_time"],
        "traffic_count": -5,
        "test_case": "invalid_numeric_negative",
    }
    invalid_numeric_type = {
        **common,
        "event_id": "injected-invalid-numeric-type",
        "event_time": first["event_time"],
        "traffic_count": "many",
        "test_case": "invalid_numeric_type",
    }
    malformed_raw = (
        '{"event_id": "injected-malformed-json", "road_id": "I94-WB", '
        '"event_time": "2012-10-02T15:00:00Z", "traffic_count": 5545, '
        '"source_label": "historical_source_replay", '
        '"is_injected_test_record": true, "test_case": "malformed_json"'
    )
    malformed_json = {
        **common,
        "event_id": "injected-malformed-json",
        "test_case": "malformed_json",
        "raw_override": malformed_raw,
    }
    return [
        out_of_order,
        duplicate,
        late,
        malformed_json,
        missing_field,
        invalid_timestamp,
        invalid_numeric_negative,
        invalid_numeric_type,
    ]


def serialize_case(case: dict) -> str:
    """Serialize one injected case, honoring an explicit malformed raw payload."""
    if "raw_override" in case:
        return str(case["raw_override"])
    return json.dumps(case, sort_keys=True)


def ensure_topics(bootstrap: str, topics: list[str], partitions: int = 3) -> None:
    """Create the required Kafka topics idempotently with replication factor 1."""
    admin = KafkaAdminClient(
        bootstrap_servers=bootstrap,
        client_id="sctp-topic-admin",
        request_timeout_ms=8000,
        api_version_auto_timeout_ms=5000,
        retry_backoff_ms=500,
    )
    try:
        existing = set(admin.list_topics())
        new_topics = [
            NewTopic(
                name=topic,
                num_partitions=partitions,
                replication_factor=1,
                configs={"retention.ms": "-1"},
            )
            for topic in topics
            if topic not in existing
        ]
        if new_topics:
            admin.create_topics(new_topics=new_topics, validate_only=False)
    except TopicAlreadyExistsError:
        pass
    finally:
        admin.close()


def _confirm_futures(
    producer: KafkaProducer,
    pending: list[tuple[str, str, object, str]],
    timeout: float = 30.0,
) -> tuple[int, list[tuple[str, str, object, str]]]:
    """Flush and resolve pending sends; return acknowledged count and failures."""
    producer.flush(timeout=timeout)
    acked = 0
    failed = []
    for key, topic, raw, future in pending:
        try:
            future.get(timeout=timeout)
            acked += 1
        except Exception as exc:  # noqa: BLE001 - retried by caller
            LOGGER.error("Delivery failed for topic=%s key=%s: %s", topic, key, exc)
            failed.append((key, topic, raw, future))
    return acked, failed


def produce_records(
    producer: KafkaProducer,
    topic: str,
    records: list[tuple[str, str]],
    rate: float,
    batch_size: int,
    max_retries: int,
) -> dict:
    """Send records with delivery confirmation, pacing, and bounded retries."""
    started = time.monotonic()
    acked = 0
    failed_total = 0
    retry_attempts = 0
    pending: list[tuple[str, str, object, str]] = []
    to_send = [(key, raw) for key, raw in records]
    attempt = 0
    while to_send:
        retry_failures: list[tuple[str, str]] = []
        pending = []
        for index, (key, raw) in enumerate(to_send):
            if rate and rate > 0:
                target = started + (acked + failed_total + index + 1) / rate
                delay = target - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
            future = producer.send(topic, key=key.encode("utf-8"), value=raw.encode("utf-8"))
            pending.append((key, topic, raw, future))
            if len(pending) >= batch_size:
                ok, failed = _confirm_futures(producer, pending)
                acked += ok
                retry_failures.extend((item[0], item[2]) for item in failed)
                pending = []
        if pending:
            ok, failed = _confirm_futures(producer, pending)
            acked += ok
            retry_failures.extend((item[0], item[2]) for item in failed)
        if not retry_failures:
            break
        attempt += 1
        if attempt > max_retries:
            failed_total += len(retry_failures)
            LOGGER.error(
                "Giving up on %d record(s) after %d retry rounds",
                len(retry_failures), max_retries,
            )
            break
        retry_attempts += len(retry_failures)
        LOGGER.warning(
            "Retrying %d failed record(s), retry round %d/%d",
            len(retry_failures), attempt, max_retries,
        )
        to_send = retry_failures
    elapsed = round(time.monotonic() - started, 3)
    return {
        "acked": acked,
        "failed": failed_total,
        "retry_attempts": retry_attempts,
        "elapsed_seconds": elapsed,
    }


def main(argv: list[str] | None = None) -> int:
    """Parse options, export Silver from HDFS, produce events, and write summary."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--silver-hdfs", default="/silver/uci_traffic_clean")
    parser.add_argument("--namenode-container", default="sctp-student-namenode-1")
    parser.add_argument("--workdir", type=Path, default=Path("outputs/streaming/silver_uci_export"))
    parser.add_argument("--bootstrap", default="localhost:29092")
    parser.add_argument("--topic", default="traffic.events")
    parser.add_argument("--limit", type=int, default=10_000)
    parser.add_argument("--start-offset", type=int, default=0,
                        help="Zero-based offset in Silver ordered by (event_time_utc, road_id)")
    parser.add_argument("--rate", type=float, default=1000.0,
                        help="Maximum events per second; 0 means unthrottled")
    parser.add_argument("--batch-size", type=int, default=500)
    parser.add_argument("--max-retries", type=int, default=3)
    parser.add_argument("--skip-tests", action="store_true")
    parser.add_argument("--allow-small", action="store_true",
                        help="Permit fewer than 10,000 genuine events for recovery tests")
    parser.add_argument("--summary", type=Path)
    parser.add_argument("--log-file", type=Path)
    args = parser.parse_args(argv)

    if args.limit < 10_000 and not args.allow_small:
        parser.error("The acceptance replay requires at least 10,000 genuine Silver events")
    if args.start_offset < 0:
        parser.error("--start-offset must be nonnegative")
    if args.rate < 0:
        parser.error("--rate must be nonnegative")

    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if args.log_file:
        args.log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(args.log_file, encoding="utf-8"))
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=handlers,
        force=True,
    )

    started_at = utc_now()
    LOGGER.info("Exporting %s from HDFS via container %s", args.silver_hdfs, args.namenode_container)
    export_hdfs_dir(args.silver_hdfs, args.workdir, args.namenode_container)
    events, source_meta = load_events_from_parquet(
        args.workdir, args.limit, args.start_offset, args.silver_hdfs, replayed_at_utc=started_at
    )
    genuine_ids = [event["event_id"] for event in events]
    replay_id = hashlib.sha256("\n".join(genuine_ids).encode("utf-8")).hexdigest()[:24]
    LOGGER.info(
        "Loaded %d genuine Silver events offsets [%d, %d) replay_id=%s",
        len(events), args.start_offset, args.start_offset + len(events) - 1, replay_id,
    )

    test_cases = [] if args.skip_tests else build_test_cases(events)
    out_of_order = [case for case in test_cases if case.get("test_case") == "out_of_order_within_watermark"]
    other_cases = [case for case in test_cases if case.get("test_case") != "out_of_order_within_watermark"]

    # Ordered stream: genuine events except the final one, the out-of-order
    # injection, the final genuine event (advances the watermark), then the
    # remaining injections.
    ordered_records: list[tuple[str, str]] = []
    for event in events[:-1]:
        ordered_records.append((event["road_id"], json.dumps(event, sort_keys=True)))
    for case in out_of_order:
        ordered_records.append((case.get("road_id", "I94-WB"), serialize_case(case)))
    ordered_records.append((events[-1]["road_id"], json.dumps(events[-1], sort_keys=True)))
    for case in other_cases:
        ordered_records.append((case.get("road_id", "I94-WB"), serialize_case(case)))

    topic_list = [
        args.topic,
        "traffic.window.metrics",
        f"{args.topic}.invalid",
        f"{args.topic}.late",
        f"{args.topic}.duplicate",
    ]
    try:
        ensure_topics(args.bootstrap, topic_list)
        producer = KafkaProducer(
            bootstrap_servers=args.bootstrap,
            acks="all",
            linger_ms=20,
            retries=5,
            request_timeout_ms=15_000,
            max_block_ms=20_000,
            api_version_auto_timeout_ms=5_000,
        )
    except Exception as exc:  # noqa: BLE001 - log broker outage and exit nonzero
        LOGGER.error(
            "Kafka broker unavailable at %s; no records were produced: %s: %s",
            args.bootstrap, type(exc).__name__, exc,
        )
        return 1
    try:
        LOGGER.info(
            "Producing %d genuine events + %d injected test records to %s at rate %.0f/s",
            len(events), len(test_cases), args.topic, args.rate,
        )
        delivery = produce_records(
            producer, args.topic, ordered_records, args.rate, args.batch_size, args.max_retries
        )
    finally:
        producer.close()

    injected_counts: dict[str, int] = {}
    for case in test_cases:
        name = str(case.get("test_case", "unknown"))
        injected_counts[name] = injected_counts.get(name, 0) + 1

    summary = {
        "generated_at_utc": utc_now(),
        "started_at_utc": started_at,
        "bootstrap": args.bootstrap,
        "topic": args.topic,
        "source": source_meta,
        "source_label": SOURCE_LABEL,
        "replay_id": replay_id,
        "rate_limit_events_per_second": args.rate if args.rate > 0 else None,
        "normal_events_planned": len(events),
        "distinct_genuine_event_ids": len(set(genuine_ids)),
        "first_genuine_event_id": genuine_ids[0],
        "last_genuine_event_id": genuine_ids[-1],
        "genuine_event_time_range": source_meta["event_time_range"],
        "total_messages_planned": len(ordered_records),
        "total_messages_acked": delivery["acked"],
        "total_messages_failed": delivery["failed"],
        "producer_retry_attempts": delivery["retry_attempts"],
        "elapsed_seconds": delivery["elapsed_seconds"],
        "injected_test_records": len(test_cases),
        "injected_counts": injected_counts,
        "injected_test_case_ids": [case.get("event_id", "injected-malformed-json") for case in test_cases],
        "source_range": {
            "start_offset": args.start_offset,
            "end_offset_exclusive": args.start_offset + len(events),
        },
        "note": (
            "Genuine events are historical UCI Silver observations replayed with "
            "original event times; injected records set is_injected_test_record=true."
        ),
    }
    text = json.dumps(summary, indent=2, sort_keys=True)
    print(text)
    if args.summary:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(text + "\n", encoding="utf-8")
    LOGGER.info(
        "Producer finished: acked=%d failed=%d injected=%d",
        delivery["acked"], delivery["failed"], len(test_cases),
    )
    return 0 if delivery["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
