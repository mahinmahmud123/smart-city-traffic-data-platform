"""Unit tests for the HDFS Silver historical replay producer."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from src.streaming.replay_producer import (
    build_test_cases,
    derive_event_id,
    load_events_from_parquet,
    serialize_case,
)


def write_silver_parquet(root: Path, rows: int = 12) -> None:
    """Write a tiny Hive-partitioned Parquet fixture shaped like Silver UCI."""
    partition = root / "direction=westbound"
    partition.mkdir(parents=True, exist_ok=True)
    base = datetime(2018, 9, 30, 6, 0, 0)
    event_times = [base + timedelta(hours=index) for index in range(rows)]
    table = pa.table(
        {
            "holiday": ["None"] * rows,
            "temp": ["280.0"] * rows,
            "rain_1h": ["0.0"] * rows,
            "snow_1h": ["0.0"] * rows,
            "clouds_all": ["10"] * rows,
            "weather_main": ["Clear"] * rows,
            "weather_description": ["clear sky"] * rows,
            "date_time": [f"2018-09-30 {index % 24:02d}:00:00" for index in range(rows)],
            "traffic_volume": [str(100 + index) for index in range(rows)],
            "event_time_utc": pa.array(event_times, type=pa.timestamp("ns")),
            "traffic_volume_value": pa.array([100 + index for index in range(rows)], type=pa.int32()),
            "temperature_kelvin": [280.0] * rows,
            "rain_1h_mm": [0.0] * rows,
            "snow_1h_mm": [0.0] * rows,
            "cloud_cover_pct": pa.array([10] * rows, type=pa.int32()),
            "road_id": ["I94-WB"] * rows,
            "road_name": ["Interstate 94"] * rows,
            "district": ["Minnesota"] * rows,
            "source_id": ["uci_metro_traffic"] * rows,
            "source_timezone": ["CST fixed UTC-06:00 interpretation"] * rows,
            "traffic_unit": ["vehicles_per_hour"] * rows,
        }
    )
    pq.write_table(table, partition / "part-00000.parquet")


class ReplayEventTests(unittest.TestCase):
    """Event construction from genuine Silver rows and labelled test injection."""

    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        write_silver_parquet(self.root)

    def tearDown(self) -> None:
        self.directory.cleanup()

    def test_events_preserve_event_time(self) -> None:
        events, meta = load_events_from_parquet(self.root, 3)
        self.assertEqual(len(events), 3)
        self.assertEqual(meta["source_total_rows"], 12)
        self.assertEqual(meta["source_hdfs_path"], "/silver/uci_traffic_clean")
        self.assertEqual(events[0]["event_time"], "2018-09-30T06:00:00Z")
        self.assertEqual(events[0]["source_timestamp"], "2018-09-30 00:00:00")
        self.assertEqual(events[0]["traffic_count"], 100)
        self.assertEqual(events[0]["direction"], "westbound")
        self.assertEqual(events[0]["source_partition"], "direction=westbound")
        self.assertEqual(events[0]["source_offset"], 0)

    def test_events_are_labelled_as_historical_replay(self) -> None:
        events, _ = load_events_from_parquet(self.root, 5)
        for event in events:
            self.assertEqual(event["source_label"], "historical_source_replay")
            self.assertFalse(event["is_injected_test_record"])
            self.assertEqual(event["source_hdfs_path"], "/silver/uci_traffic_clean")

    def test_limit_and_start_offset_are_respected(self) -> None:
        events, meta = load_events_from_parquet(self.root, 2, start_offset=2)
        self.assertEqual([event["event_time"] for event in events],
                         ["2018-09-30T08:00:00Z", "2018-09-30T09:00:00Z"])
        self.assertEqual(meta["start_offset"], 2)
        self.assertEqual(meta["limit"], 2)
        self.assertEqual(events[0]["source_offset"], 2)

    def test_event_id_is_deterministic_and_unique(self) -> None:
        events, _ = load_events_from_parquet(self.root, 12)
        ids = [event["event_id"] for event in events]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(events[0]["event_id"], derive_event_id("I94-WB", "2018-09-30T06:00:00Z"))
        again, _ = load_events_from_parquet(self.root, 12)
        self.assertEqual(ids, [event["event_id"] for event in again])

    def test_start_offset_outside_dataset_fails_loudly(self) -> None:
        with self.assertRaises(ValueError):
            load_events_from_parquet(self.root, 200)

    def test_test_cases_are_labelled_and_cover_required_categories(self) -> None:
        events, _ = load_events_from_parquet(self.root, 6)
        cases = build_test_cases(events)
        labels = {case["test_case"] for case in cases}
        self.assertEqual(
            labels,
            {
                "out_of_order_within_watermark",
                "duplicate_event_id",
                "expired_late_event",
                "malformed_json",
                "missing_required_field_traffic_count",
                "invalid_timestamp",
                "invalid_numeric_negative",
                "invalid_numeric_type",
            },
        )
        self.assertTrue(all(case["is_injected_test_record"] for case in cases))
        malformed = next(case for case in cases if case["test_case"] == "malformed_json")
        with self.assertRaises(json.JSONDecodeError):
            json.loads(serialize_case(malformed))
        missing = next(case for case in cases if case["test_case"] == "missing_required_field_traffic_count")
        self.assertNotIn("traffic_count", missing)
        negative = next(case for case in cases if case["test_case"] == "invalid_numeric_negative")
        self.assertLess(negative["traffic_count"], 0)
        invalid_type = next(case for case in cases if case["test_case"] == "invalid_numeric_type")
        self.assertNotIsInstance(invalid_type["traffic_count"], int)

    def test_duplicate_keeps_event_id(self) -> None:
        events, _ = load_events_from_parquet(self.root, 6)
        duplicate = next(c for c in build_test_cases(events) if c["test_case"] == "duplicate_event_id")
        self.assertEqual(duplicate["event_id"], events[-1]["event_id"])

    def test_late_event_moves_back_in_time(self) -> None:
        events, _ = load_events_from_parquet(self.root, 6)
        late = next(c for c in build_test_cases(events) if c["test_case"] == "expired_late_event")
        original = datetime.fromisoformat(events[0]["event_time"].replace("Z", "+00:00"))
        injected = datetime.fromisoformat(late["event_time"].replace("Z", "+00:00"))
        self.assertLess(injected, original)
        self.assertNotEqual(late["event_id"], events[0]["event_id"])

    def test_out_of_order_event_is_within_watermark_offset(self) -> None:
        events, _ = load_events_from_parquet(self.root, 6)
        out_of_order = next(
            c for c in build_test_cases(events) if c["test_case"] == "out_of_order_within_watermark"
        )
        base = datetime.fromisoformat(events[-2]["event_time"].replace("Z", "+00:00"))
        injected = datetime.fromisoformat(out_of_order["event_time"].replace("Z", "+00:00"))
        self.assertEqual((base - injected), timedelta(seconds=30))
        self.assertEqual(out_of_order["source_label"], "historical_source_replay")


if __name__ == "__main__":
    unittest.main()
