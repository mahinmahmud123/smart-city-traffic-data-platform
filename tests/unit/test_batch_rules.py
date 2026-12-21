"""Unit tests for the dependency-free T03 batch rules."""

from __future__ import annotations

import pytest

from src.batch.rules import (
    TLC_MAX_DURATION_MINUTES,
    classify_traffic_volume,
    is_plausible_tlc_duration,
    is_weekend_iso_day,
)


class TestTrafficVolumeCategory:
    def test_low_band_includes_zero_and_excludes_upper_boundary(self) -> None:
        assert classify_traffic_volume(0) == "low"
        assert classify_traffic_volume(999) == "low"

    def test_medium_band_boundaries(self) -> None:
        assert classify_traffic_volume(1_000) == "medium"
        assert classify_traffic_volume(2_999) == "medium"

    def test_high_band_boundary(self) -> None:
        assert classify_traffic_volume(3_000) == "high"

    def test_negative_volume_is_rejected(self) -> None:
        with pytest.raises(ValueError):
            classify_traffic_volume(-1)


class TestTlcDuration:
    def test_positive_duration_within_limit_is_plausible(self) -> None:
        assert is_plausible_tlc_duration(0.1)
        assert is_plausible_tlc_duration(TLC_MAX_DURATION_MINUTES)

    def test_zero_negative_and_missing_durations_are_implausible(self) -> None:
        assert not is_plausible_tlc_duration(0)
        assert not is_plausible_tlc_duration(-5)
        assert not is_plausible_tlc_duration(None)

    def test_duration_above_24_hours_is_implausible(self) -> None:
        assert not is_plausible_tlc_duration(TLC_MAX_DURATION_MINUTES + 0.01)


class TestWeekend:
    def test_saturday_and_sunday_are_weekend(self) -> None:
        assert is_weekend_iso_day(6)
        assert is_weekend_iso_day(7)

    def test_weekdays_are_not_weekend(self) -> None:
        for day in range(1, 6):
            assert not is_weekend_iso_day(day)
