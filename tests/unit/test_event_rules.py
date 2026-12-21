"""Unit tests for the pure streaming validation and window aggregation rules."""

from __future__ import annotations

import json
import unittest

from src.streaming.event_rules import aggregate_window, parse_event_time, validate_event


class EventValidationTests(unittest.TestCase):
    """Validation rules mirror the PyFlink job's ValidateTrafficEvent function."""

    def test_accepts_valid_historical_event(self) -> None:
        raw = json.dumps(
            {
                "event_id": "uci-silver-abc",
                "road_id": "I94-WB",
                "source_label": "historical_source_replay",
                "event_time": "2012-10-02T15:00:00Z",
                "traffic_count": 5545,
                "is_injected_test_record": False,
            }
        )
        result = validate_event(raw)
        self.assertTrue(result["valid"])
        self.assertEqual(result["event_time_ms"], 1349190000000)
        self.assertIsNone(result["error"])

    def test_rejects_malformed_json(self) -> None:
        result = validate_event('{"event_id": "broken"')
        self.assertFalse(result["valid"])
        self.assertIn("JSONDecodeError", result["error"])

    def test_rejects_missing_required_field(self) -> None:
        raw = json.dumps(
            {
                "event_id": "x",
                "road_id": "I94-WB",
                "source_label": "historical_source_replay",
                "event_time": "2012-10-02T15:00:00Z",
            }
        )
        result = validate_event(raw)
        self.assertFalse(result["valid"])
        self.assertIn("missing required field: traffic_count", result["error"])

    def test_rejects_timestamp_without_offset(self) -> None:
        raw = json.dumps(
            {
                "event_id": "x",
                "road_id": "I94-WB",
                "source_label": "historical_source_replay",
                "event_time": "2012-10-02T15:00:00",
                "traffic_count": 10,
            }
        )
        result = validate_event(raw)
        self.assertFalse(result["valid"])
        self.assertIn("UTC offset", result["error"])

    def test_rejects_invalid_timestamp(self) -> None:
        raw = json.dumps(
            {
                "event_id": "x",
                "road_id": "I94-WB",
                "source_label": "historical_source_replay",
                "event_time": "not-a-timestamp",
                "traffic_count": 10,
            }
        )
        self.assertFalse(validate_event(raw)["valid"])

    def test_rejects_negative_and_non_integer_and_boolean_counts(self) -> None:
        base = {
            "event_id": "x",
            "road_id": "I94-WB",
            "source_label": "historical_source_replay",
            "event_time": "2012-10-02T15:00:00Z",
        }
        for bad in (-1, 1.5, "many", True):
            result = validate_event(json.dumps({**base, "traffic_count": bad}))
            self.assertFalse(result["valid"], bad)

    def test_rejects_wrong_source_label(self) -> None:
        raw = json.dumps(
            {
                "event_id": "x",
                "road_id": "I94-WB",
                "source_label": "live_traffic",
                "event_time": "2012-10-02T15:00:00Z",
                "traffic_count": 10,
            }
        )
        self.assertFalse(validate_event(raw)["valid"])

    def test_parse_event_time_normalizes_to_utc(self) -> None:
        parsed = parse_event_time("2012-10-02T09:00:00-06:00")
        self.assertEqual(parsed.isoformat(), "2012-10-02T15:00:00+00:00")


class WindowAggregationTests(unittest.TestCase):
    """Window rows satisfy the traffic_window_metrics_v1 contract fields."""

    def test_aggregate_window_sums_counts_and_sets_contract_fields(self) -> None:
        window_start = 1349190000000
        row = aggregate_window(
            "I94-WB",
            window_start,
            window_start + 300_000,
            [{"traffic_count": 10}, {"traffic_count": 25}],
            window_start + 240_000,
        )
        self.assertEqual(row["road_id"], "I94-WB")
        self.assertEqual(row["window_start_utc"], "2012-10-02T15:00:00Z")
        self.assertEqual(row["window_end_utc"], "2012-10-02T15:05:00Z")
        self.assertEqual(row["event_count"], 2)
        self.assertEqual(row["traffic_count_total"], 35)
        self.assertIsNone(row["late_event_count"])
        self.assertEqual(row["source_label"], "historical_source_replay")
        self.assertEqual(row["engine_status"], "live_flink")
        self.assertEqual(row["product_version"], "1.0.0")
        self.assertEqual(row["delivery_guarantee"], "at_least_once_kafka_sink")
        self.assertIn("120s allowed lateness", row["late_data_policy"])


if __name__ == "__main__":
    unittest.main()
