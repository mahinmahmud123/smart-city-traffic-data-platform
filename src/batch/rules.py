"""Unit-testable rules shared by the T03 Spark batch job.

Keeping the thresholds in a dependency-free module lets the host test suite
validate the same boundaries the Spark expressions use, without importing
PySpark on the 8 GB host.
"""

from __future__ import annotations

UCI_MIN_TRAFFIC_VOLUME = 0
UCI_MAX_TRAFFIC_VOLUME = 10_000
UCI_MIN_TEMPERATURE_K = 200.0
UCI_MAX_TEMPERATURE_K = 340.0
UCI_MIN_CLOUD_COVER_PCT = 0
UCI_MAX_CLOUD_COVER_PCT = 100

TLC_MAX_TRIP_DISTANCE_MILES = 500.0
TLC_MAX_FARE_USD = 2_000.0
TLC_MAX_DURATION_MINUTES = 1_440.0
TLC_MIN_LOCATION_ID = 1
TLC_MAX_LOCATION_ID = 265
TLC_MIN_PICKUP_DATE = "2024-01-01"
TLC_MAX_PICKUP_DATE_EXCLUSIVE = "2024-02-01"

TRAFFIC_VOLUME_LOW_MAX = 1_000
TRAFFIC_VOLUME_MEDIUM_MAX = 3_000


def classify_traffic_volume(volume: int) -> str:
    """Classify an hourly vehicle count into a documented bucket.

    Args:
        volume: Non-negative vehicles per hour.

    Returns:
        ``"low"``, ``"medium"`` or ``"high"``.

    Raises:
        ValueError: If the volume is negative.
    """
    if volume < 0:
        raise ValueError("traffic volume must be non-negative")
    if volume < TRAFFIC_VOLUME_LOW_MAX:
        return "low"
    if volume < TRAFFIC_VOLUME_MEDIUM_MAX:
        return "medium"
    return "high"


def is_plausible_tlc_duration(minutes: float | None) -> bool:
    """Return true when a trip duration is positive and at most 24 hours."""
    return minutes is not None and 0 < minutes <= TLC_MAX_DURATION_MINUTES


def is_weekend_iso_day(iso_day_of_week: int) -> bool:
    """Return true for Saturday (6) and Sunday (7) in ISO numbering."""
    return iso_day_of_week in (6, 7)
