"""Integration checks over produced artifacts.

Each test skips with an explicit instruction when the corresponding pipeline
stage has not run yet, so a partial environment never produces a false failure
or a false pass.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPORTS = PROJECT_ROOT / "outputs" / "reports"
PRODUCTS = PROJECT_ROOT / "outputs" / "products"
STREAMING = PROJECT_ROOT / "outputs" / "streaming"
BENCHMARKS = PROJECT_ROOT / "outputs" / "benchmarks"


def read_json(path: Path):
    """Read a JSON artifact."""
    return json.loads(path.read_text(encoding="utf-8"))


class IngestionArtifactTests(unittest.TestCase):
    """AC01 evidence: manifests and counts."""

    def test_source_inventory_has_four_sources(self) -> None:
        """All four official sources are represented exactly once."""
        path = REPORTS / "source_inventory.json"
        if not path.is_file():
            self.skipTest("Run scripts/10_acquire_data.ps1 first")
        inventory = read_json(path)
        identifiers = [source["source_id"] for source in inventory["sources"]]
        self.assertEqual(len(identifiers), 4)
        self.assertEqual(len(set(identifiers)), 4)

    def test_uci_row_count_is_documented(self) -> None:
        """The well-known UCI row count is recorded without rounding tricks."""
        path = REPORTS / "source_inventory.json"
        if not path.is_file():
            self.skipTest("Run scripts/10_acquire_data.ps1 first")
        inventory = read_json(path)
        uci = next(s for s in inventory["sources"] if s["source_id"] == "uci_metro_traffic")
        self.assertGreaterEqual(int(uci["row_count"]), 48_000)


class BatchArtifactTests(unittest.TestCase):
    """AC03/AC05 evidence: reconciliation and SQL outputs."""

    def test_uci_reconciliation(self) -> None:
        """Every raw row is accepted, quarantined, or a duplicate."""
        path = REPORTS / "spark_batch_summary.json"
        if not path.is_file():
            self.skipTest("Run scripts/30_run_batch.ps1 first")
        summary = read_json(path)
        uci = summary["uci"]
        self.assertTrue(uci["reconciliation_passed"])
        self.assertEqual(
            uci["input_rows"],
            uci["accepted_rows"] + uci["quarantined_rows"] + uci["duplicate_rows"],
        )

    def test_hourly_and_feature_grains_match(self) -> None:
        """The feature product has exactly one row per hourly product row."""
        path = REPORTS / "spark_batch_summary.json"
        if not path.is_file():
            self.skipTest("Run scripts/30_run_batch.ps1 first")
        summary = read_json(path)
        self.assertEqual(summary["uci"]["hourly_rows"], summary["uci"]["feature_rows"])

    def test_large_scale_threshold(self) -> None:
        """At least one million distinct TLC business records are verified."""
        path = REPORTS / "spark_batch_summary.json"
        if not path.is_file():
            self.skipTest("Run scripts/30_run_batch.ps1 first")
        summary = read_json(path)
        self.assertGreaterEqual(summary["tlc"]["distinct_business_records"], 1_000_000)

    def test_weather_reconciliation(self) -> None:
        """Weather rows are typed or explicitly rejected as invalid timestamps."""
        path = REPORTS / "spark_batch_summary.json"
        if not path.is_file():
            self.skipTest("Run scripts/30_run_batch.ps1 first")
        summary = read_json(path)
        weather = summary["weather"]
        self.assertTrue(weather["reconciliation_passed"])
        self.assertEqual(
            weather["rows"] + weather["quarantined_rows"],
            summary["reconciliation"]["weather"]["input"],
        )

    def test_every_stage_wrote_output(self) -> None:
        """Each module wrote a non-empty Parquet output and reconciled its block."""
        path = REPORTS / "spark_batch_summary.json"
        if not path.is_file():
            self.skipTest("Run scripts/30_run_batch.ps1 first")
        summary = read_json(path)
        for name in ("uci", "weather", "tlc"):
            self.assertGreater(int(summary["stages"][name]["output_bytes"]), 0, name)
            self.assertTrue(summary["reconciliation"][name]["balanced"], name)

    def test_sql_outputs_exist(self) -> None:
        """Five Spark SQL analyses produced CSV, SQL, and plan files."""
        directory = REPORTS / "sql"
        if not directory.is_dir():
            self.skipTest("Run scripts/30_run_batch.ps1 first")
        for index in range(1, 6):
            matches = list(directory.glob(f"q{index}_*.csv"))
            self.assertTrue(matches, f"q{index} CSV is missing")
            plan = list(directory.glob(f"q{index}_*_plan.txt"))
            self.assertTrue(plan, f"q{index} plan is missing")


class ProductContractTests(unittest.TestCase):
    """AC07 evidence: four products validate against their contracts."""

    def test_catalogue_lists_four_products(self) -> None:
        """The catalogue contains exactly the four assessed products."""
        path = PRODUCTS / "product_catalog.json"
        if not path.is_file():
            self.skipTest("Run scripts/70_publish_products.ps1 first")
        catalogue = read_json(path)
        self.assertEqual(
            set(catalogue["products"]),
            {
                "traffic_hourly_v1",
                "traffic_features_v1",
                "road_image_manifest_v1",
                "traffic_window_metrics_v1",
            },
        )

    def test_all_contracts_pass(self) -> None:
        """Every published product passes its JSON contract."""
        path = PRODUCTS / "product_catalog.json"
        if not path.is_file():
            self.skipTest("Run scripts/70_publish_products.ps1 first")
        catalogue = read_json(path)
        validation = catalogue["validation"]
        self.assertTrue(validation["all_passed"], validation)
        for name, result in validation["results"].items():
            self.assertTrue(result["passed"], name)


class StreamingArtifactTests(unittest.TestCase):
    """AC04/AC08 evidence: replay volume and recovery."""

    def test_replay_meets_volume_and_case_routing(self) -> None:
        """At least 10,000 windowed events and labelled side-topic cases."""
        path = STREAMING / "streaming_evidence.json"
        if not path.is_file():
            self.skipTest("Run scripts/60_materialize_streaming.ps1 first")
        evidence = read_json(path)
        self.assertGreaterEqual(evidence["sum_event_count_in_window_rows"], 10_000)
        self.assertGreaterEqual(evidence["invalid_messages_read"], 2)
        self.assertGreaterEqual(evidence["late_messages_read"], 1)
        self.assertGreaterEqual(evidence["duplicate_messages_read"], 1)
        self.assertEqual(evidence["delivery_guarantee_observed"], "at_least_once_kafka_sink")

    def test_recovery_savepoint_exists(self) -> None:
        """A completed savepoint is recorded."""
        path = PROJECT_ROOT / "evidence" / "AC08" / "recovery" / "02_savepoint.txt"
        if not path.is_file():
            self.skipTest("Run scripts/56_recovery_test.ps1 first")
        self.assertIn("Savepoint completed", path.read_text(encoding="utf-8", errors="replace"))


class BenchmarkArtifactTests(unittest.TestCase):
    """AC06 evidence: repetitions and controlled method."""

    def test_each_strategy_has_three_measured_runs(self) -> None:
        """Four strategies, at least three measured runs each."""
        path = BENCHMARKS / "benchmark_report.json"
        if not path.is_file():
            self.skipTest("Run scripts/40_run_benchmark.ps1 first")
        report = read_json(path)
        measured = [m for m in report["measurements"] if m["phase"] == "measured"]
        groups: dict[str, int] = {}
        for record in measured:
            key = f"{record['experiment']}/{record['strategy']}"
            groups[key] = groups.get(key, 0) + 1
        self.assertEqual(len(groups), 4, groups)
        self.assertTrue(all(count >= 3 for count in groups.values()), groups)

    def test_query_logic_is_held_constant(self) -> None:
        """The report must declare controlled method, not just numbers."""
        path = BENCHMARKS / "benchmark_report.json"
        if not path.is_file():
            self.skipTest("Run scripts/40_run_benchmark.ps1 first")
        report = read_json(path)
        self.assertTrue(report["method"]["query_logic_held_constant"])
        self.assertTrue(report["method"]["source_range_held_constant"])


if __name__ == "__main__":
    unittest.main()
