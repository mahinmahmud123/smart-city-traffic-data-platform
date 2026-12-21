"""Integration tests for dashboard source availability, contracts and traceability."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import pandas as pd

from src.visualisation.data import (
    PRODUCT_NAMES,
    load_catalog,
    load_product_dataset,
    preflight,
    read_csv_artifact,
    read_json_artifact,
)
from src.visualisation.data.source_trace import to_markdown

ROOT = Path(__file__).resolve().parents[2]


class DashboardSourceAvailabilityTests(unittest.TestCase):
    def test_preflight_passes(self) -> None:
        result = preflight(ROOT)
        self.assertTrue(result["ok"], result["missing"])

    def test_catalogue_contains_exactly_four_official_products(self) -> None:
        catalog = load_catalog(ROOT)
        self.assertEqual(set(catalog["products"]), set(PRODUCT_NAMES))
        self.assertEqual(len(PRODUCT_NAMES), 4)
        self.assertEqual(
            set(PRODUCT_NAMES),
            {
                "traffic_hourly_v1",
                "traffic_features_v1",
                "road_image_manifest_v1",
                "traffic_window_metrics_v1",
            },
        )
        self.assertIn("tlc_daily_zone_v1", catalog.get("additional_datasets", {}))
        self.assertEqual(catalog["validation"]["all_passed"], True)

    def test_each_product_loads_and_validates_against_contract(self) -> None:
        catalog = load_catalog(ROOT)
        expected_rows = {
            "traffic_hourly_v1": 40565,
            "traffic_features_v1": 40565,
            "road_image_manifest_v1": 7481,
            "traffic_window_metrics_v1": 13000,
        }
        for name in PRODUCT_NAMES:
            with self.subTest(product=name):
                dataset = load_product_dataset(name, ROOT, catalog=catalog)
                self.assertTrue(dataset.passed)
                self.assertEqual(dataset.validation["rows_failed"], 0)
                self.assertTrue(dataset.integrity["files_verified"])
                self.assertEqual(dataset.row_count, expected_rows[name])
                self.assertEqual(dataset.row_count, int(catalog["products"][name]["record_count"]))
                self.assertEqual(dataset.validation["rows_checked"], expected_rows[name])
                self.assertTrue(dataset.source_files)

    def test_contract_schemas_match_published_product_columns(self) -> None:
        catalog = load_catalog(ROOT)
        for name in PRODUCT_NAMES:
            with self.subTest(product=name):
                contract = json.loads((ROOT / "contracts" / f"{name}.schema.json").read_text(encoding="utf-8"))
                self.assertEqual(contract["title"], name)
                self.assertTrue(contract["required"])
                dataset = load_product_dataset(name, ROOT, catalog=catalog)
                self.assertEqual(set(dataset.frame.columns), set(contract["properties"]))

    def test_source_trace_document_is_generated_from_registry(self) -> None:
        doc = ROOT / "docs" / "VISUALISATION_SOURCE_TRACE.md"
        self.assertTrue(doc.is_file())
        self.assertEqual(doc.read_text(encoding="utf-8").strip(), to_markdown().strip())


class DashboardEvidenceTests(unittest.TestCase):
    def test_lineage_contains_sources_and_products(self) -> None:
        lineage = read_json_artifact("outputs/reports/lineage.json", ROOT)
        node_ids = {node["id"] for node in lineage["nodes"]}
        self.assertTrue(
            {
                "uci_metro_traffic",
                "nyc_tlc_trips",
                "open_meteo_archive",
                "uci_traffic_clean",
                "weather_hourly_clean",
                "tlc_trips_clean",
                "traffic_hourly",
                "traffic_features",
                "tlc_daily_zone",
            }
            <= node_ids
        )
        self.assertGreaterEqual(len(lineage["edges"]), 5)
        edge_pairs = {(edge["from"], edge["to"]) for edge in lineage["edges"]}
        self.assertTrue(
            {
                ("uci_metro_traffic", "uci_traffic_clean"),
                ("uci_traffic_clean", "traffic_hourly_v1"),
                ("traffic_hourly_v1", "traffic_features_v1"),
                ("nyc_tlc_trips", "tlc_trips_clean"),
                ("tlc_trips_clean", "tlc_daily_zone_v1"),
                ("open_meteo_archive", "weather_hourly_clean"),
            }
            <= edge_pairs
        )
        for edge in lineage["edges"]:
            self.assertTrue(edge.get("from"))
            self.assertTrue(edge.get("to"))
            self.assertTrue(edge.get("operation"))

    def test_quality_reconciliation_is_balanced(self) -> None:
        quality = read_json_artifact("outputs/reports/quality_report.json", ROOT)
        for key in ("uci", "tlc"):
            block = quality[key]
            self.assertTrue(block["reconciliation_passed"])
            self.assertEqual(
                block["input_rows"],
                block["accepted_rows"] + block["quarantined_rows"] + block["duplicate_rows"],
            )
        self.assertEqual(quality["weather"]["accepted_rows"], 52560)
        self.assertEqual(quality["weather"]["readback_rows"], 52560)

    def test_historical_replay_and_delivery_boundary_labels(self) -> None:
        evidence = read_json_artifact("outputs/streaming/streaming_evidence.json", ROOT)
        self.assertEqual(evidence["source_label"], "historical_source_replay")
        self.assertEqual(evidence["delivery_guarantee_observed"], "at_least_once_kafka_sink")
        windows = load_product_dataset("traffic_window_metrics_v1", ROOT)
        self.assertEqual(set(windows.frame["source_label"].dropna().unique()), {"historical_source_replay"})
        self.assertEqual(
            set(windows.frame["delivery_guarantee"].dropna().unique()),
            {"at_least_once_kafka_sink"},
        )
        self.assertEqual(int(windows.frame["event_count"].sum()), 13000)

    def test_recovery_case_evidence_present(self) -> None:
        recovery = read_json_artifact("evidence/AC08/recovery/recovery_verification.json", ROOT)
        self.assertTrue(recovery["passed"])
        self.assertTrue(recovery["metrics_growth_confirmed"])
        self.assertTrue(recovery["duplicate_routing_confirmed"])
        self.assertEqual(recovery["new_distinct_window_rows_after_resume"], 1000)
        for relative in (
            "evidence/AC08/recovery/02_savepoint.txt",
            "evidence/AC08/recovery/04_kafka_outage.txt",
            "evidence/AC08/recovery/06_resume_from_savepoint.txt",
            "evidence/AC08/recovery/09_duplicate_resend.txt",
        ):
            self.assertTrue((ROOT / relative).is_file(), relative)

    def test_kitti_metadata_only_disclosure(self) -> None:
        limitations = read_json_artifact("evidence/AC07/kitti_limitations.json", ROOT)
        self.assertEqual(limitations["manifest_rows"], 7481)
        self.assertFalse(limitations["image_availability"])
        self.assertEqual(limitations["images_downloaded"], 0)
        self.assertFalse(limitations["image_files_present"])
        manifest = load_product_dataset("road_image_manifest_v1", ROOT).frame
        self.assertEqual(len(manifest), 7481)
        self.assertTrue(manifest["image_available"].eq(False).all())
        self.assertTrue(manifest["label_available"].eq(True).all())
        self.assertEqual(int(manifest["file_size_bytes"].notna().sum()), 0)
        self.assertEqual(int(manifest["sha256"].notna().sum()), 0)
        self.assertEqual(int(manifest["object_count"].sum()), 51865)

    def test_feature_temporal_split_counts(self) -> None:
        features = load_product_dataset("traffic_features_v1", ROOT).frame
        counts = features["temporal_split"].value_counts().to_dict()
        self.assertEqual(int(counts["train"]), 32128)
        self.assertEqual(int(counts["test"]), 8437)

    def test_benchmark_and_sql_values_are_exact(self) -> None:
        benchmark = read_json_artifact("outputs/benchmarks/benchmark_report.json", ROOT)
        stats = benchmark["statistics"]
        self.assertEqual(stats["A_csv_vs_parquet/csv"]["median_seconds"], 0.479)
        self.assertEqual(stats["A_csv_vs_parquet/parquet"]["median_seconds"], 0.205)
        self.assertEqual(stats["B_partitioned_vs_unpartitioned/partitioned_parquet"]["median_seconds"], 0.203)
        self.assertEqual(stats["B_partitioned_vs_unpartitioned/unpartitioned_parquet"]["median_seconds"], 0.206)
        inputs = benchmark["inputs"]
        self.assertAlmostEqual(float(inputs["csv_bytes"]) / float(inputs["parquet_bytes"]), 3.97, places=2)
        summary = read_json_artifact("outputs/reports/spark_batch_summary.json", ROOT)
        self.assertEqual(len(summary["sql_analyses"]), 5)
        for name in (
            "q1_hourly_volume_profile.csv",
            "q2_weekday_weekend.csv",
            "q3_monthly_traffic_distribution.csv",
            "q4_tlc_daily_trips.csv",
            "q5_tlc_weekday_weekend.csv",
        ):
            frame = read_csv_artifact(f"outputs/reports/sql/{name}", ROOT)
            self.assertIsInstance(frame, pd.DataFrame)
            self.assertGreater(len(frame), 0)


if __name__ == "__main__":
    unittest.main()
