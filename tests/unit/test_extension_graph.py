"""X01 tests for the genuine NYC TLC zone mobility graph."""

from __future__ import annotations

import json
import math
import shutil
import tempfile
import unittest
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

from src.extensions.graph.builder import (
    GRAPH_PRODUCT_NAME,
    TLC_MAX_ZONE,
    TLC_MIN_ZONE,
    build_mobility_graph,
    verify_graph_outputs,
)

ROOT = Path(__file__).resolve().parents[2]
GRAPH_DIR = ROOT / "outputs" / "extensions" / "graph"
SAMPLE_DIR = ROOT / "evidence" / "extensions" / "X01" / "silver_sample"


class GraphArtifactTests(unittest.TestCase):
    def test_graph_outputs_exist_and_pass_verification(self) -> None:
        result = verify_graph_outputs(GRAPH_DIR)
        self.assertTrue(result["passed"], result["checks"])
        self.assertTrue(all(result["checks"].values()))

    def test_counts_aggregation_and_identifiers(self) -> None:
        summary = json.loads((GRAPH_DIR / "graph_summary.json").read_text(encoding="utf-8"))
        metadata = json.loads((GRAPH_DIR / "graph_metadata.json").read_text(encoding="utf-8"))
        nodes = pq.read_table(GRAPH_DIR / "nodes.parquet").to_pandas()
        edges = pq.read_table(GRAPH_DIR / "edges.parquet").to_pandas()
        metrics = pq.read_table(GRAPH_DIR / "node_metrics.parquet").to_pandas()
        self.assertEqual(metadata["product_name"], GRAPH_PRODUCT_NAME)
        self.assertEqual(summary["node_count"], 262)
        self.assertEqual(summary["edge_count"], 26029)
        self.assertEqual(summary["represented_trips"], 2773811)
        self.assertEqual(summary["input_rows_scanned"], 2926120)
        self.assertEqual(summary["excluded_invalid_zone_rows"], 0)
        self.assertEqual(summary["excluded_self_loop_rows"], 152309)
        # Reconciliation of genuine Silver rows: represented + self loops = input rows
        self.assertEqual(summary["represented_trips"] + summary["excluded_self_loop_rows"], summary["input_rows_scanned"])
        self.assertEqual(len(nodes), summary["node_count"])
        self.assertEqual(len(edges), summary["edge_count"])
        self.assertEqual(len(metrics), summary["node_count"])
        self.assertFalse(edges.duplicated(["source_zone_id", "target_zone_id"]).any())
        self.assertTrue((edges["trip_count"] > 0).all())
        self.assertTrue((edges["source_zone_id"] != edges["target_zone_id"]).all())
        self.assertEqual(int(edges["trip_count"].sum()), summary["represented_trips"])
        for frame, cols in [(nodes, ["zone_id"]), (metrics, ["zone_id"]), (edges, ["source_zone_id", "target_zone_id"])]:
            for col in cols:
                self.assertTrue(frame[col].between(TLC_MIN_ZONE, TLC_MAX_ZONE).all(), col)
        self.assertTrue((metrics["weighted_degree"] == metrics["weighted_in_degree"] + metrics["weighted_out_degree"]).all())
        self.assertAlmostEqual(float(metrics["pagerank"].sum()), 1.0, places=6)
        self.assertTrue(all(math.isfinite(float(v)) and float(v) >= 0 for v in metrics["pagerank"]))
        self.assertTrue(all(math.isfinite(float(v)) and float(v) >= 0 for v in metrics["betweenness"]))
        self.assertTrue((metrics["betweenness"] <= 1.0).all())
        self.assertTrue(metrics["community_id"].notna().all())
        self.assertEqual(metrics["community_id"].nunique(), summary["community_count"])
        self.assertTrue(0.0 <= summary["modularity"] <= 1.0)

    def test_methodology_metadata_discloses_weights_and_limitations(self) -> None:
        metadata = json.loads((GRAPH_DIR / "graph_metadata.json").read_text(encoding="utf-8"))
        self.assertTrue(metadata["graph"]["directed"])
        self.assertTrue(metadata["graph"]["weighted"])
        self.assertEqual(metadata["graph"]["edge_weight"], "trip_count (number of observed accepted yellow-taxi trips)")
        algorithms = metadata["algorithms"]
        self.assertEqual(algorithms["pagerank"]["weight"], "weight")
        self.assertIn("1 / log1p(trip_count)", algorithms["betweenness"]["distance_transform"])
        self.assertIn("undirected projection", algorithms["community"]["projection"])
        self.assertEqual(algorithms["community"]["seed"], 42)
        limitations = " ".join(metadata["limitations"]).lower()
        self.assertIn("not a verified physical road network", limitations)
        self.assertIn("no official zone lookup", limitations)
        self.assertEqual(metadata["source"]["hdfs_path"], "hdfs://namenode:9000/silver/tlc_trips_clean")
        self.assertIn("101_build_mobility_graph.ps1", metadata["reproduction"]["command"])

    def test_repeatable_generation_on_genuine_silver_subset(self) -> None:
        sample_files = sorted(SAMPLE_DIR.rglob("*.parquet")) if SAMPLE_DIR.is_dir() else []
        if not sample_files:
            self.skipTest("Genuine Silver sample fixture not present")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            input_dir = tmp_path / "input"
            input_dir.mkdir()
            for path in sample_files:
                shutil.copy2(path, input_dir / path.name)
            out1 = tmp_path / "out1"
            out2 = tmp_path / "out2"
            r1 = build_mobility_graph(input_dir, out1, batch_size=2500)
            r2 = build_mobility_graph(input_dir, out2, batch_size=1000)
            self.assertEqual(r1.node_count, r2.node_count)
            self.assertEqual(r1.edge_count, r2.edge_count)
            self.assertEqual(r1.represented_trips, r2.represented_trips)
            self.assertEqual(r1.community_count, r2.community_count)
            self.assertGreater(r1.node_count, 0)
            self.assertGreater(r1.edge_count, 0)
            for filename in ["nodes.parquet", "edges.parquet", "node_metrics.parquet"]:
                first = pq.read_table(out1 / filename).to_pandas()
                second = pq.read_table(out2 / filename).to_pandas()
                pd.testing.assert_frame_equal(first, second)
            self.assertTrue(verify_graph_outputs(out1)["passed"])
            meta = json.loads((out1 / "graph_metadata.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["preprocessing"]["batch_size"], 2500)
            self.assertEqual(meta["graph"]["represented_trips"], r1.represented_trips)


if __name__ == "__main__":
    unittest.main()
