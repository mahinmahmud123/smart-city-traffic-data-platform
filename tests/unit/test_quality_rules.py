"""Unit tests for the executable quality-rule catalogue."""

from __future__ import annotations

import unittest

from src.quality.rules import (
    TLC_MAX_DISTANCE_MILES,
    UCI_MAX_VOLUME,
    evaluate_tlc_row,
    evaluate_uci_row,
    reconcile,
)


def valid_uci_row() -> dict:
    """Return one row that satisfies every UCI rule."""
    return {
        "date_time": "2018-09-30 23:00:00",
        "traffic_volume": "1200",
        "temp": "285.15",
        "rain_1h": "0.0",
        "snow_1h": "0.0",
        "clouds_all": "40",
    }


def valid_tlc_row() -> dict:
    """Return one row that satisfies every TLC rule."""
    return {
        "tpep_pickup_datetime": "2024-01-02 08:15:00",
        "tpep_dropoff_datetime": "2024-01-02 08:35:00",
        "PULocationID": "132",
        "DOLocationID": "236",
        "trip_distance": "2.4",
        "fare_amount": "14.5",
    }


class UciRuleTests(unittest.TestCase):
    """Boundary tests for the UCI rule set."""

    def test_valid_row_has_no_violations(self) -> None:
        """A well-formed row passes cleanly."""
        self.assertEqual(evaluate_uci_row(valid_uci_row()), [])

    def test_volume_boundaries_are_inclusive(self) -> None:
        """0 and the documented maximum are accepted."""
        for volume in (0, UCI_MAX_VOLUME):
            row = valid_uci_row() | {"traffic_volume": str(volume)}
            self.assertEqual(evaluate_uci_row(row), [], volume)

    def test_negative_and_excessive_volume_are_rejected(self) -> None:
        """Negative and above-maximum counts are quarantined."""
        for volume in ("-1", str(UCI_MAX_VOLUME + 1)):
            reasons = evaluate_uci_row(valid_uci_row() | {"traffic_volume": volume})
            self.assertIn("invalid_traffic_volume", reasons)

    def test_unparseable_volume_is_rejected(self) -> None:
        """A blank count is a violation rather than a zero."""
        reasons = evaluate_uci_row(valid_uci_row() | {"traffic_volume": ""})
        self.assertIn("invalid_traffic_volume", reasons)

    def test_temperature_outside_physical_range_is_rejected(self) -> None:
        """199 K and 341 K are outside the accepted band."""
        for temperature in ("199.9", "340.1"):
            reasons = evaluate_uci_row(valid_uci_row() | {"temp": temperature})
            self.assertIn("invalid_temperature", reasons)

    def test_cloud_cover_is_bounded(self) -> None:
        """Percentages outside 0-100 are rejected."""
        reasons = evaluate_uci_row(valid_uci_row() | {"clouds_all": "101"})
        self.assertIn("invalid_cloud_cover", reasons)

    def test_negative_rain_is_rejected(self) -> None:
        """Rainfall cannot be negative."""
        reasons = evaluate_uci_row(valid_uci_row() | {"rain_1h": "-0.1"})
        self.assertIn("invalid_rain", reasons)

    def test_invalid_timestamp_is_rejected(self) -> None:
        """A non-ISO date is rejected with an explicit reason."""
        reasons = evaluate_uci_row(valid_uci_row() | {"date_time": "30/09/2018"})
        self.assertIn("invalid_time", reasons)

    def test_every_violation_is_reported(self) -> None:
        """Multiple simultaneous violations are all returned."""
        reasons = evaluate_uci_row(
            {"date_time": "bad", "traffic_volume": "-5", "temp": "0",
             "rain_1h": "-1", "snow_1h": "-1", "clouds_all": "500"}
        )
        self.assertGreaterEqual(len(reasons), 6)


class TlcRuleTests(unittest.TestCase):
    """Boundary tests for the TLC rule set."""

    def test_valid_row_has_no_violations(self) -> None:
        """A well-formed trip passes cleanly."""
        self.assertEqual(evaluate_tlc_row(valid_tlc_row()), [])

    def test_nonpositive_duration_is_rejected(self) -> None:
        """Dropoff must be strictly after pickup."""
        row = valid_tlc_row() | {"tpep_dropoff_datetime": "2024-01-02 08:15:00"}
        self.assertIn("nonpositive_duration", evaluate_tlc_row(row))

    def test_pickup_outside_month_is_rejected(self) -> None:
        """The accepted window is the published month only."""
        row = valid_tlc_row() | {
            "tpep_pickup_datetime": "2024-02-01 00:00:00",
            "tpep_dropoff_datetime": "2024-02-01 00:10:00",
        }
        self.assertIn("pickup_outside_period", evaluate_tlc_row(row))

    def test_distance_boundaries(self) -> None:
        """0 and 500 miles are accepted; just above is not."""
        self.assertEqual(
            evaluate_tlc_row(valid_tlc_row() | {"trip_distance": "0"}), []
        )
        self.assertEqual(
            evaluate_tlc_row(valid_tlc_row() | {"trip_distance": str(TLC_MAX_DISTANCE_MILES)}),
            [],
        )
        reasons = evaluate_tlc_row(
            valid_tlc_row() | {"trip_distance": str(TLC_MAX_DISTANCE_MILES + 0.1)}
        )
        self.assertIn("invalid_trip_distance", reasons)

    def test_location_id_bounds(self) -> None:
        """Zone IDs outside 1-265 are rejected."""
        for location in ("0", "266"):
            row = valid_tlc_row() | {"PULocationID": location}
            self.assertIn("invalid_location_id", evaluate_tlc_row(row))

    def test_negative_fare_is_rejected(self) -> None:
        """A negative base fare is not a valid trip."""
        reasons = evaluate_tlc_row(valid_tlc_row() | {"fare_amount": "-1"})
        self.assertIn("invalid_fare_amount", reasons)


class ReconciliationTests(unittest.TestCase):
    """Tests for the mutually exclusive disposition accounting."""

    def test_exact_reconciliation(self) -> None:
        """Dispositions must sum to the raw count."""
        self.assertTrue(reconcile(100, 90, 8, 2))

    def test_lost_rows_are_detected(self) -> None:
        """A missing row fails the check."""
        self.assertFalse(reconcile(100, 90, 8, 1))


if __name__ == "__main__":
    unittest.main()
