"""Unit tests for dashboard data-access helpers, transforms and source trace."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.visualisation.data import (
    DashboardDataError,
    ensure_columns,
    prepare_feature_split_summary,
    prepare_hourly_profile,
    prepare_streaming_timeseries,
    prepare_traffic_trends,
    prepare_volume_histogram,
    prepare_weekday_weekend,
    prepare_window_distribution,
    read_csv_artifact,
    read_json_artifact,
)
from src.visualisation.data.source_trace import TRACE_ENTRIES, entries_for_page, to_markdown


class ArtifactReaderTests(unittest.TestCase):
    def test_missing_json_raises_clear_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(DashboardDataError) as context:
                read_json_artifact("outputs/missing.json", tmp)
            self.assertIn("not found", str(context.exception).lower())

    def test_invalid_json_raises_clear_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.json"
            path.write_text("{not json", encoding="utf-8")
            with self.assertRaises(DashboardDataError):
                read_json_artifact("broken.json", tmp)

    def test_missing_csv_raises_clear_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(DashboardDataError):
                read_csv_artifact("missing.csv", tmp)

    def test_empty_csv_raises_clear_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.csv"
            path.write_text("a,b\n", encoding="utf-8")
            with self.assertRaises(DashboardDataError):
                read_csv_artifact("empty.csv", tmp)


class TransformTests(unittest.TestCase):
    def test_hourly_profile_groups_by_utc_hour(self) -> None:
        frame = pd.DataFrame(
            {
                "window_start_utc": [
                    "2024-01-01T00:00:00Z",
                    "2024-01-02T00:00:00Z",
                    "2024-01-01T01:00:00Z",
                ],
                "traffic_volume_total": [100, 300, 50],
            }
        )
        profile = prepare_hourly_profile(frame)
        self.assertEqual(profile["hour_of_day_utc"].tolist(), [0, 1])
        self.assertAlmostEqual(float(profile.loc[profile["hour_of_day_utc"] == 0, "avg_volume"].iloc[0]), 200.0)
        self.assertEqual(int(profile.loc[profile["hour_of_day_utc"] == 0, "observations"].iloc[0]), 2)

    def test_trend_and_histogram_shapes(self) -> None:
        frame = pd.DataFrame(
            {
                "window_start_utc": ["2024-01-05T00:00:00Z", "2024-01-06T00:00:00Z"],
                "traffic_volume_total": [10, 30],
            }
        )
        trend = prepare_traffic_trends(frame, frequency="MS")
        self.assertEqual(len(trend), 1)
        self.assertEqual(int(trend["observations"].iloc[0]), 2)
        hist = prepare_volume_histogram(frame, bins=4)
        self.assertEqual(int(hist["window_count"].sum()), 2)

    def test_weekday_weekend_uses_contract_fields(self) -> None:
        frame = pd.DataFrame(
            {
                "window_start_utc": ["2024-01-05T00:00:00Z", "2024-01-06T00:00:00Z"],
                "is_weekend_utc": [False, True],
                "traffic_volume_target": [100, 40],
            }
        )
        result = prepare_weekday_weekend(frame)
        values = dict(zip(result["day_class"], result["avg_volume"]))
        self.assertEqual(set(values), {"weekday", "weekend"})
        self.assertAlmostEqual(float(values["weekday"]), 100.0)
        self.assertAlmostEqual(float(values["weekend"]), 40.0)

    def test_feature_split_summary_respects_temporal_split(self) -> None:
        frame = pd.DataFrame(
            {
                "temporal_split": ["train", "train", "test"],
                "traffic_volume_target": [100, 200, 150],
                "traffic_volume_category": ["low", "high", "low"],
                "lag_1_hour_available": [True, True, False],
                "window_start_utc": [
                    "2024-01-01T00:00:00Z",
                    "2024-01-01T01:00:00Z",
                    "2024-01-01T02:00:00Z",
                ],
                "temporal_split_note": ["chronological split"] * 3,
                "hour_of_day_utc": [0, 1, 2],
                "day_of_week_utc": [1, 1, 1],
                "month_utc": [1, 1, 1],
                "is_weekend_utc": [False, False, False],
                "lag_1_hour_volume": [None, 100, 200],
            }
        )
        result = prepare_feature_split_summary(frame)
        meta = result["meta"]
        self.assertEqual(meta["train_rows"], 2)
        self.assertEqual(meta["test_rows"], 1)
        self.assertEqual(meta["lag_missing_rows"], 1)
        self.assertIn("chronological split", meta["cutoff_note"])

    def test_streaming_transforms_sum_windows(self) -> None:
        frame = pd.DataFrame(
            {
                "window_start_utc": ["2024-01-01T00:00:00Z", "2024-01-01T00:05:00Z"],
                "traffic_count_total": [10, 20],
                "event_count": [1, 1],
                "road_id": ["I94-WB", "I94-WB"],
            }
        )
        series = prepare_streaming_timeseries(frame, frequency="h")
        self.assertEqual(len(series), 1)
        self.assertEqual(int(series["traffic_count_total"].iloc[0]), 30)
        self.assertEqual(int(series["window_rows"].iloc[0]), 2)
        hist = prepare_window_distribution(frame, bins=4)
        self.assertEqual(int(hist["window_count"].sum()), 2)


class MissingColumnTests(unittest.TestCase):
    def test_ensure_columns_reports_missing_names(self) -> None:
        frame = pd.DataFrame({"window_start_utc": ["2024-01-01T00:00:00Z"]})
        with self.assertRaises(DashboardDataError) as context:
            ensure_columns(frame, ["window_start_utc", "traffic_volume_total"], "Test chart")
        self.assertIn("traffic_volume_total", str(context.exception))

    def test_prepare_profile_missing_volume_column(self) -> None:
        frame = pd.DataFrame({"window_start_utc": ["2024-01-01T00:00:00Z"]})
        with self.assertRaises(DashboardDataError):
            prepare_hourly_profile(frame)

    def test_prepare_weekday_missing_flag_column(self) -> None:
        frame = pd.DataFrame(
            {"window_start_utc": ["2024-01-01T00:00:00Z"], "traffic_volume_target": [1]}
        )
        with self.assertRaises(DashboardDataError):
            prepare_weekday_weekend(frame)

    def test_prepare_streaming_missing_columns(self) -> None:
        frame = pd.DataFrame({"window_start_utc": ["2024-01-01T00:00:00Z"]})
        with self.assertRaises(DashboardDataError):
            prepare_streaming_timeseries(frame)

    def test_feature_summary_missing_split_column(self) -> None:
        frame = pd.DataFrame({"window_start_utc": ["2024-01-01T00:00:00Z"]})
        with self.assertRaises(DashboardDataError):
            prepare_feature_split_summary(frame)


class SourceTraceTests(unittest.TestCase):
    def test_all_five_pages_have_trace_entries(self) -> None:
        core_pages = {
            "Overview",
            "Traffic Analytics",
            "Streaming Analytics",
            "Data Products",
            "Quality & Performance",
        }
        extension_pages = {
            "Mobility Graph Analytics",
            "Semantic Data Discovery",
            "API Explorer",
        }
        pages = {entry["page"] for entry in TRACE_ENTRIES}
        self.assertTrue(core_pages.issubset(pages))
        self.assertEqual(pages, core_pages | extension_pages)
        for page in core_pages | extension_pages:
            self.assertTrue(entries_for_page(page), page)

    def test_every_trace_entry_has_required_documentation_fields(self) -> None:
        required = {"page", "visualisation", "source", "location", "fields", "transformation", "units", "filters", "limitations"}
        for entry in TRACE_ENTRIES:
            self.assertTrue(required <= set(entry), entry.get("visualisation"))
            for key in required:
                self.assertTrue(str(entry[key]).strip(), f"{entry.get('visualisation')} missing {key}")

    def test_markdown_contains_required_disclosures(self) -> None:
        markdown = to_markdown()
        self.assertIn("Visualisation Source Trace", markdown)
        self.assertIn("historical", markdown.lower())
        self.assertIn("KITTI", markdown)
        self.assertIn("metadata-only", markdown.lower())
        for page in ["Overview", "Traffic Analytics", "Streaming Analytics", "Data Products", "Quality & Performance"]:
            self.assertIn(f"## {page}", markdown)
        self.assertIn("traffic_hourly_v1", markdown)
        self.assertIn("traffic_features_v1", markdown)
        self.assertIn("road_image_manifest_v1", markdown)
        self.assertIn("traffic_window_metrics_v1", markdown)


if __name__ == "__main__":
    unittest.main()
