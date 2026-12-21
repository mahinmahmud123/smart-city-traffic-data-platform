"""Executable quality-rule catalogue used by unit tests and documentation.

The Spark job expresses the same rules as distributed Column expressions. This
module provides a small, dependency-free reference implementation so each rule's
boundary can be tested without a cluster. ``docs/DATA_QUALITY_REPORT.md`` records
the mapping between these rules and the Spark implementation.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

UCI_MAX_VOLUME = 10_000
TEMPERATURE_MIN_K = 200.0
TEMPERATURE_MAX_K = 340.0
TLC_MAX_DISTANCE_MILES = 500.0
TLC_MAX_FARE_USD = 2_000.0


@dataclass(frozen=True)
class Rule:
    """One named, versioned quality rule."""

    rule_id: str
    severity: str
    description: str


UCI_RULES = (
    Rule("UCI-01", "fatal", "Required columns exist and the CSV header is readable."),
    Rule("UCI-02", "quarantine", "date_time parses as yyyy-MM-dd HH:mm:ss."),
    Rule("UCI-03", "quarantine", "traffic_volume parses as an integer in [0, 10000]."),
    Rule("UCI-04", "quarantine", "temp parses as a finite Kelvin value in [200, 340]."),
    Rule("UCI-05", "quarantine", "rain_1h and snow_1h parse as finite, nonnegative millimetres."),
    Rule("UCI-06", "quarantine", "clouds_all parses as an integer percentage in [0, 100]."),
    Rule("UCI-07", "duplicate", "Only one row per (road_id, event_time_utc) is accepted."),
)
TLC_RULES = (
    Rule("TLC-01", "fatal", "Required pickup/dropoff/fare/location columns exist."),
    Rule("TLC-02", "quarantine", "Pickup and dropoff timestamps parse and duration is positive."),
    Rule("TLC-03", "quarantine", "Pickup date lies inside the published 2024-01 month."),
    Rule("TLC-04", "quarantine", "trip_distance is finite and in [0, 500] miles."),
    Rule("TLC-05", "quarantine", "fare_amount is finite and in [0, 2000] USD."),
    Rule("TLC-06", "quarantine", "Pickup and dropoff location IDs are in [1, 265]."),
    Rule("TLC-07", "duplicate", "Only one row per composite trip business key is accepted."),
)


def _number(value: object) -> float | None:
    """Parse a numeric value, returning ``None`` on failure."""
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def evaluate_uci_row(row: dict) -> list[str]:
    """Return every UCI rule violation for one source-like dictionary."""
    reasons: list[str] = []
    try:
        parsed = datetime.strptime(str(row["date_time"]), "%Y-%m-%d %H:%M:%S")
    except (KeyError, TypeError, ValueError):
        parsed = None
        reasons.append("invalid_time")
    volume = _number(row.get("traffic_volume"))
    if volume is None or volume < 0 or volume > UCI_MAX_VOLUME:
        reasons.append("invalid_traffic_volume")
    temperature = _number(row.get("temp"))
    if (
        temperature is None
        or temperature < TEMPERATURE_MIN_K
        or temperature > TEMPERATURE_MAX_K
    ):
        reasons.append("invalid_temperature")
    for field, reason in (("rain_1h", "invalid_rain"), ("snow_1h", "invalid_snow")):
        value = _number(row.get(field))
        if value is None or value < 0:
            reasons.append(reason)
    clouds = _number(row.get("clouds_all"))
    if clouds is None or clouds < 0 or clouds > 100:
        reasons.append("invalid_cloud_cover")
    return reasons


def evaluate_tlc_row(row: dict) -> list[str]:
    """Return every TLC rule violation for one source-like dictionary."""
    reasons: list[str] = []
    try:
        pickup = datetime.fromisoformat(str(row["tpep_pickup_datetime"]))
        dropoff = datetime.fromisoformat(str(row["tpep_dropoff_datetime"]))
    except (KeyError, TypeError, ValueError):
        pickup = dropoff = None
        reasons.append("invalid_time")
    if pickup is not None and dropoff is not None:
        if dropoff <= pickup:
            reasons.append("nonpositive_duration")
        if not (datetime(2024, 1, 1) <= pickup < datetime(2024, 2, 1)):
            reasons.append("pickup_outside_period")
    distance = _number(row.get("trip_distance"))
    if distance is None or distance < 0 or distance > TLC_MAX_DISTANCE_MILES:
        reasons.append("invalid_trip_distance")
    fare = _number(row.get("fare_amount"))
    if fare is None or fare < 0 or fare > TLC_MAX_FARE_USD:
        reasons.append("invalid_fare_amount")
    for field in ("PULocationID", "DOLocationID"):
        location = _number(row.get(field))
        if location is None or location < 1 or location > 265:
            reasons.append("invalid_location_id")
            break
    return reasons


def reconcile(raw: int, accepted: int, quarantined: int, duplicates: int) -> bool:
    """Return true when the mutually exclusive dispositions explain every raw row."""
    return raw == accepted + quarantined + duplicates
