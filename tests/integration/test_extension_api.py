"""X03 integration tests exercising every REST API endpoint with real verified data."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from src.api.main import app

ROOT = Path(__file__).resolve().parents[2]
GRAPH_SUMMARY = json.loads((ROOT / "outputs" / "extensions" / "graph" / "graph_summary.json").read_text(encoding="utf-8"))
BENCHMARK = json.loads((ROOT / "outputs" / "benchmarks" / "benchmark_report.json").read_text(encoding="utf-8"))
CATALOG = json.loads((ROOT / "outputs" / "products" / "product_catalog.json").read_text(encoding="utf-8"))
PRODUCT_NAMES = [
    "traffic_hourly_v1",
    "traffic_features_v1",
    "road_image_manifest_v1",
    "traffic_window_metrics_v1",
]


def assert_success_envelope(test: unittest.TestCase, body: dict) -> None:
    test.assertEqual(body.get("api_version"), "v1")
    test.assertTrue(body.get("generated_at_utc", "").endswith("Z"))
    test.assertIn("data", body) if "rows" not in body else None


class RestApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.client.__exit__(None, None, None)

    def test_health_docs_and_openapi(self) -> None:
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["api_version"], "v1")
        data = body["data"]
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["service"], "sctp-rest-api")
        self.assertEqual(data["version"], "1.0.0")
        self.assertEqual(data["api_version"], "v1")
        self.assertTrue(data["read_only"])
        self.assertEqual(data["official_products"], 4)
        self.assertTrue(data["graph_available"])
        self.assertTrue(data["discovery_manifest_present"])

        docs = self.client.get("/docs")
        self.assertEqual(docs.status_code, 200)
        self.assertIn("swagger", docs.text.lower())
        openapi = self.client.get("/openapi.json")
        self.assertEqual(openapi.status_code, 200)
        spec = openapi.json()
        self.assertEqual(spec["info"]["version"], "1.0.0")
        paths = spec["paths"]
        required = [
            "/health",
            "/api/v1/catalog",
            "/api/v1/products",
            "/api/v1/products/{product_name}",
            "/api/v1/products/{product_name}/sample",
            "/api/v1/traffic/hourly",
            "/api/v1/streaming/windows",
            "/api/v1/quality/summary",
            "/api/v1/benchmarks",
            "/api/v1/graph/zones",
            "/api/v1/graph/edges",
            "/api/v1/graph/metrics",
            "/api/v1/discovery/search",
        ]
        for path in required:
            self.assertIn(path, paths, path)
            self.assertIn("get", paths[path], path)
            for method in paths[path]:
                self.assertIn(method, {"get", "parameters"}, f"Only GET allowed: {path} {method}")

    def test_catalog_and_products_endpoints(self) -> None:
        r = self.client.get("/api/v1/catalog")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["api_version"], "v1")
        self.assertEqual(r.json()["source"], "outputs/products/product_catalog.json")
        data = r.json()["data"]
        self.assertEqual(set(data["products"]), set(PRODUCT_NAMES))
        self.assertEqual(data["student_id"], "231091015")

        r = self.client.get("/api/v1/products")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["count"], 4)
        self.assertEqual([p["name"] for p in body["data"]], PRODUCT_NAMES)
        for product in body["data"]:
            self.assertEqual(product["version"], "1.0.0")
            self.assertTrue(product["validation_passed"])
            self.assertGreater(product["row_count"], 0)
            self.assertTrue(product["official_t07_product"])
            self.assertTrue(product["hdfs_path"])
        counts = {p["name"]: p["row_count"] for p in body["data"]}
        self.assertEqual(counts, {
            "traffic_hourly_v1": 40565,
            "traffic_features_v1": 40565,
            "road_image_manifest_v1": 7481,
            "traffic_window_metrics_v1": 13000,
        })

        for name in PRODUCT_NAMES:
            detail = self.client.get(f"/api/v1/products/{name}")
            self.assertEqual(detail.status_code, 200, name)
            payload = detail.json()["data"]
            self.assertEqual(payload["product_name"], name)
            self.assertIn("properties", payload["contract"])
            self.assertTrue(payload["contract"]["required"])
            self.assertTrue(payload["validation"]["passed"])
            self.assertIn("readback_copies", payload["source_files"])
            self.assertEqual(payload["catalogue_entry"]["product_name"], name)

        missing = self.client.get("/api/v1/products/not_a_product")
        self.assertEqual(missing.status_code, 404)
        err = missing.json()
        self.assertEqual(err["api_version"], "v1")
        self.assertEqual(err["error"]["code"], "not_found")
        self.assertIn("Unknown product", err["error"]["message"])
        self.assertIsNone(err["error"]["details"].get("rows"))

    def test_product_samples_validate_limits_and_kitti_disclosure(self) -> None:
        for name in PRODUCT_NAMES:
            r = self.client.get(f"/api/v1/products/{name}/sample", params={"limit": 3})
            self.assertEqual(r.status_code, 200, name)
            body = r.json()
            self.assertEqual(body["product_name"], name)
            self.assertEqual(body["limit"], 3)
            self.assertEqual(body["returned_rows"], 3)
            self.assertEqual(len(body["rows"]), 3)
            self.assertTrue(body["validation"]["passed"])
            self.assertGreater(len(body["columns"]), 3)
            if name == "road_image_manifest_v1":
                for row in body["rows"]:
                    self.assertFalse(row["image_available"])
                    self.assertIsNone(row["file_size_bytes"])
                    self.assertIsNone(row["sha256"])
        bad_limit = self.client.get("/api/v1/products/traffic_hourly_v1/sample", params={"limit": 0})
        self.assertEqual(bad_limit.status_code, 422)
        self.assertEqual(bad_limit.json()["error"]["code"], "validation_error")
        too_big = self.client.get("/api/v1/products/traffic_hourly_v1/sample", params={"limit": 101})
        self.assertEqual(too_big.status_code, 422)
        unknown = self.client.get("/api/v1/products/nope/sample")
        self.assertEqual(unknown.status_code, 404)
        self.assertEqual(unknown.json()["error"]["code"], "not_found")

    def test_traffic_hourly_filters_and_pagination(self) -> None:
        r = self.client.get("/api/v1/traffic/hourly", params={"page_size": 5})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["product_name"], "traffic_hourly_v1")
        self.assertEqual(body["pagination"]["total_items"], 40565)
        self.assertEqual(body["pagination"]["page"], 1)
        self.assertEqual(body["pagination"]["page_size"], 5)
        self.assertEqual(body["pagination"]["total_pages"], 8113)
        self.assertTrue(body["pagination"]["has_next"])
        self.assertFalse(body["pagination"]["has_previous"])
        self.assertEqual(len(body["rows"]), 5)
        self.assertIn("window_start_utc", body["columns"])

        page2 = self.client.get("/api/v1/traffic/hourly", params={"page": 2, "page_size": 5}).json()
        self.assertTrue(page2["pagination"]["has_previous"])
        self.assertNotEqual(page2["rows"][0]["window_start_utc"], body["rows"][0]["window_start_utc"])

        filtered = self.client.get(
            "/api/v1/traffic/hourly",
            params={
                "start_date": "2018-01-01",
                "end_date": "2018-01-01",
                "road_id": "I94-WB",
                "direction": "westbound",
                "hour_from": 8,
                "hour_to": 9,
                "page_size": 100,
            },
        ).json()
        self.assertGreater(filtered["pagination"]["total_items"], 0)
        self.assertEqual(filtered["filters"]["road_id"], "I94-WB")
        for row in filtered["rows"]:
            self.assertTrue(row["window_start_utc"].startswith("2018-01-01"))
            self.assertEqual(row["road_id"], "I94-WB")
            self.assertEqual(row["direction"], "westbound")
            self.assertIn(int(row["window_start_utc"][11:13]), (8, 9))

        self.assertEqual(self.client.get("/api/v1/traffic/hourly", params={"page": 0}).status_code, 422)
        self.assertEqual(self.client.get("/api/v1/traffic/hourly", params={"page_size": 501}).status_code, 422)
        self.assertEqual(self.client.get("/api/v1/traffic/hourly", params={"hour_from": 12, "hour_to": 3}).status_code, 422)
        self.assertEqual(self.client.get("/api/v1/traffic/hourly", params={"start_date": "01-01-2018"}).status_code, 422)
        self.assertEqual(
            self.client.get("/api/v1/traffic/hourly", params={"start_date": "2018-02-01", "end_date": "2018-01-01"}).status_code,
            422,
        )

    def test_streaming_windows_labels_and_filters(self) -> None:
        r = self.client.get("/api/v1/streaming/windows", params={"page_size": 10})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["product_name"], "traffic_window_metrics_v1")
        self.assertEqual(body["delivery_guarantee"], "at_least_once_kafka_sink")
        self.assertEqual(body["source_label"], "historical_source_replay")
        self.assertEqual(body["pagination"]["total_items"], 13000)
        self.assertEqual(len(body["rows"]), 10)
        for row in body["rows"]:
            self.assertEqual(row["delivery_guarantee"], "at_least_once_kafka_sink")
            self.assertEqual(row["source_label"], "historical_source_replay")
            self.assertNotIn("exactly_once", json.dumps(row).lower())

        filtered = self.client.get(
            "/api/v1/streaming/windows",
            params={"start_date": "2012-10-02", "end_date": "2012-10-02", "road_id": "I94-WB", "page_size": 100},
        ).json()
        self.assertGreater(filtered["pagination"]["total_items"], 0)
        for row in filtered["rows"]:
            self.assertTrue(row["window_start_utc"].startswith("2012-10-02"))
            self.assertEqual(row["road_id"], "I94-WB")
        self.assertEqual(self.client.get("/api/v1/streaming/windows", params={"page_size": 0}).status_code, 422)
        self.assertEqual(
            self.client.get("/api/v1/streaming/windows", params={"start_date": "2012-10-03", "end_date": "2012-10-02"}).status_code,
            422,
        )

    def test_quality_and_benchmarks_exact_values(self) -> None:
        q = self.client.get("/api/v1/quality/summary")
        self.assertEqual(q.status_code, 200)
        qdata = q.json()["data"]
        self.assertEqual(qdata["tlc"]["accepted_rows"], 2926120)
        self.assertEqual(qdata["tlc"]["quarantined_rows"], 38371)
        self.assertEqual(qdata["tlc"]["duplicate_rows"], 133)
        self.assertEqual(qdata["uci"]["accepted_rows"], 40565)
        self.assertEqual(qdata["weather"]["accepted_rows"], 52560)
        self.assertTrue(qdata["tlc"]["reconciliation_passed"])

        b = self.client.get("/api/v1/benchmarks")
        self.assertEqual(b.status_code, 200)
        bdata = b.json()["data"]
        stats = bdata["statistics"]
        self.assertEqual(stats["A_csv_vs_parquet/csv"]["median_seconds"], 0.479)
        self.assertEqual(stats["A_csv_vs_parquet/parquet"]["median_seconds"], 0.205)
        self.assertEqual(bdata["inputs"]["csv_bytes"], 20465042)
        self.assertEqual(bdata["inputs"]["parquet_bytes"], 5158966)
        self.assertEqual(bdata["dataset"]["rows"], 238959)

    def test_graph_endpoints_and_filters(self) -> None:
        metrics = self.client.get("/api/v1/graph/metrics")
        self.assertEqual(metrics.status_code, 200)
        body = metrics.json()
        self.assertEqual(body["product_name"], "zone_mobility_graph_v1")
        summary = body["data"]["summary"]
        metadata = body["data"]["metadata"]
        self.assertEqual(summary["node_count"], 262)
        self.assertEqual(summary["edge_count"], 26029)
        self.assertEqual(summary["represented_trips"], 2773811)
        self.assertTrue(summary["all_checks_passed"])
        self.assertEqual(summary["community_count"], 4)
        self.assertEqual(summary["node_count"], GRAPH_SUMMARY["node_count"])
        self.assertEqual(metadata["version"], "1.0.0")
        self.assertIn("distance_transform", metadata["algorithms"]["betweenness"])
        self.assertIn("not a verified physical road network", " ".join(metadata["limitations"]).lower())

        zones = self.client.get("/api/v1/graph/zones", params={"page_size": 5}).json()
        self.assertEqual(zones["api_version"], "v1")
        self.assertEqual(zones["pagination"]["total_items"], 262)
        self.assertEqual(len(zones["rows"]), 5)
        self.assertEqual([r["weighted_degree"] for r in zones["rows"]], sorted([r["weighted_degree"] for r in zones["rows"]], reverse=True))
        top_zone = summary["top_origins"][0]["zone_id"]
        self.assertIn(top_zone, [r["zone_id"] for r in self.client.get("/api/v1/graph/zones", params={"page_size": 20}).json()["rows"]])

        community = self.client.get("/api/v1/graph/zones", params={"community_id": 0, "page_size": 500}).json()
        expected_community = next(c for c in summary["communities"] if c["community_id"] == 0)
        self.assertEqual(community["pagination"]["total_items"], expected_community["zone_count"])
        for row in community["rows"]:
            self.assertEqual(row["community_id"], 0)

        pagerank_sorted = self.client.get(
            "/api/v1/graph/zones", params={"sort": "pagerank", "order": "desc", "page_size": 1}
        ).json()
        self.assertEqual(pagerank_sorted["rows"][0]["pagerank_rank"], 1)
        self.assertGreater(pagerank_sorted["rows"][0]["pagerank"], 0.0)

        edges = self.client.get("/api/v1/graph/edges", params={"page_size": 5}).json()
        self.assertEqual(edges["api_version"], "v1")
        self.assertEqual(edges["pagination"]["total_items"], 26029)
        top_edge = summary["top_edges"][0]
        self.assertEqual(edges["rows"][0]["source_zone_id"], top_edge["source_zone_id"])
        self.assertEqual(edges["rows"][0]["target_zone_id"], top_edge["target_zone_id"])
        self.assertEqual(edges["rows"][0]["trip_count"], top_edge["trip_count"])

        edge_filter = self.client.get(
            "/api/v1/graph/edges",
            params={"source_zone": 237, "target_zone": 236, "min_trips": 1},
        ).json()
        self.assertEqual(edge_filter["pagination"]["total_items"], 1)
        self.assertEqual(edge_filter["rows"][0]["trip_count"], top_edge["trip_count"])
        self.assertEqual(self.client.get("/api/v1/graph/edges", params={"target_zone": 300}).status_code, 422)
        self.assertEqual(self.client.get("/api/v1/graph/zones", params={"sort": "bogus"}).status_code, 422)
        self.assertEqual(self.client.get("/api/v1/graph/zones", params={"page_size": 501}).status_code, 422)

    def test_discovery_search_and_metadata_filter(self) -> None:
        manifest = json.loads((ROOT / "outputs" / "extensions" / "discovery" / "index_manifest.json").read_text(encoding="utf-8"))
        r = self.client.get(
            "/api/v1/discovery/search",
            params={"q": "Find five-minute streaming traffic metrics", "top_k": 5},
        )
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["api_version"], "v1")
        self.assertEqual(body["query"], "Find five-minute streaming traffic metrics")
        self.assertEqual(body["top_k"], 5)
        self.assertEqual(body["embedding_model"], "BAAI/bge-small-en-v1.5")
        self.assertEqual(body["count"], len(body["results"]))
        self.assertEqual(len(body["results"]), 5)
        scores = [row["score"] for row in body["results"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        for row in body["results"]:
            self.assertTrue(row["doc_id"])
            self.assertTrue(row["source_path"])
            self.assertTrue(row["source_filename"])
            self.assertTrue(row["document_category"])
            self.assertIn(row["embedding_model"], ("BAAI/bge-small-en-v1.5",))
            self.assertIn("schema_fields", row)
        self.assertTrue(any("stream" in (row["source_path"] + row["text"]).lower() for row in body["results"]))

        filtered = self.client.get(
            "/api/v1/discovery/search",
            params={"q": "schema fields and data types", "top_k": 5, "category": "product_contract"},
        )
        self.assertEqual(filtered.status_code, 200)
        fbody = filtered.json()
        self.assertEqual(fbody["filters"]["category"], "product_contract")
        self.assertGreater(len(fbody["results"]), 0)
        for row in fbody["results"]:
            self.assertEqual(row["document_category"], "product_contract")
            self.assertEqual(row["product_name"], row["product_name"])
            self.assertTrue(row["schema_fields"] or row["source_filename"])

        filtered_product = self.client.get(
            "/api/v1/discovery/search",
            params={"q": "metadata only road image manifest", "top_k": 3, "product": "road_image_manifest_v1"},
        ).json()
        self.assertGreater(len(filtered_product["results"]), 0)
        for row in filtered_product["results"]:
            self.assertEqual(row["product_name"], "road_image_manifest_v1")

        self.assertEqual(self.client.get("/api/v1/discovery/search", params={"q": ""}).status_code, 422)
        self.assertEqual(self.client.get("/api/v1/discovery/search", params={"q": "traffic", "top_k": 21}).status_code, 422)
        self.assertEqual(
            self.client.get("/api/v1/discovery/search", params={"q": "traffic", "category": "bad category!"}).status_code,
            422,
        )
        self.assertEqual(self.client.get("/api/v1/discovery/search").status_code, 422)
        self.assertEqual(manifest["embedding_model"], "BAAI/bge-small-en-v1.5")

    def test_read_only_and_structured_errors_and_cors(self) -> None:
        for method, path in [("post", "/api/v1/products"), ("put", "/health"), ("delete", "/api/v1/catalog"), ("patch", "/health")]:
            r = getattr(self.client, method)(path)
            self.assertEqual(r.status_code, 405, (method, path))
            body = r.json()
            self.assertEqual(body["api_version"], "v1")
            self.assertEqual(body["error"]["code"], "method_not_allowed")

        unknown = self.client.get("/api/v1/does-not-exist")
        self.assertEqual(unknown.status_code, 404)
        self.assertEqual(unknown.json()["error"]["code"], "not_found")

        invalid = self.client.get("/api/v1/traffic/hourly", params={"page": "abc"})
        self.assertEqual(invalid.status_code, 422)
        self.assertEqual(invalid.json()["error"]["code"], "validation_error")
        self.assertIsInstance(invalid.json()["error"]["details"], list)

        cors_ok = self.client.get("/health", headers={"Origin": "http://127.0.0.1:8501"})
        self.assertEqual(cors_ok.headers.get("access-control-allow-origin"), "http://127.0.0.1:8501")
        cors_evil = self.client.get("/health", headers={"Origin": "http://evil.example"})
        self.assertNotEqual(cors_evil.headers.get("access-control-allow-origin"), "http://evil.example")


if __name__ == "__main__":
    unittest.main()
