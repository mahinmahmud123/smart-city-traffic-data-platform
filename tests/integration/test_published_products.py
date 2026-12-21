"""Integration checks over the independently read-back T07 published products.

The tests inspect the actual Parquet bytes copied from HDFS by the publisher
into ``evidence/AC07/readback_copies/`` (fresh ``hdfs dfs -get`` snapshot) and
the machine-readable catalogue/evidence produced alongside them. They skip
explicitly when T07 publication has not run yet.
"""

from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

import pyarrow.parquet as pq

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = PROJECT_ROOT / "evidence" / "AC07"
READBACK = EVIDENCE / "readback_copies"
PRODUCTS = PROJECT_ROOT / "outputs" / "products"
CONTRACTS = PROJECT_ROOT / "contracts"
REPORTS = PROJECT_ROOT / "outputs" / "reports"

OFFICIAL_PRODUCTS = [
    "traffic_hourly_v1",
    "traffic_features_v1",
    "road_image_manifest_v1",
    "traffic_window_metrics_v1",
]
EXPECTED_COUNTS = {
    "traffic_hourly_v1": 40_565,
    "traffic_features_v1": 40_565,
    "road_image_manifest_v1": 7_481,
    "traffic_window_metrics_v1": 13_000,
}
EXPECTED_STAGING_SHA256 = "b94a30c8b280b5e2031f88a37b44d4a761d89470e6c85fe7f2aa5810994594bb"
EXPECTED_HOURLY_DATASET_SHA = "58b7cabc009a45bd42605ad856fd8c254e73714658e5c3b7aec41ed45c881748"
EXPECTED_FEATURES_DATASET_SHA = "45bbdf3d0bfdb31289cfbea604b158da7607c930810b172f6f8b04c8cf556e61"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require_published(testcase: unittest.TestCase) -> None:
    if not (EVIDENCE / "product_readback_verification.json").is_file():
        testcase.skipTest("Run scripts/70_publish_products.ps1 first")


def product_table(name: str):
    directory = READBACK / name
    if not directory.is_dir():
        return None
    return pq.read_table(directory)


class PublishedCatalogueTests(unittest.TestCase):
    """AC07: catalogue completeness, contracts, and metadata."""

    def test_catalogue_lists_exactly_four_official_products(self) -> None:
        require_published(self)
        catalogue = read_json(PRODUCTS / "product_catalog.json")
        self.assertEqual(set(catalogue["products"]), set(OFFICIAL_PRODUCTS))
        self.assertEqual(len(catalogue["products"]), 4)
        self.assertEqual(set(catalogue["additional_datasets"]), {"tlc_daily_zone_v1"})
        self.assertFalse(catalogue["additional_datasets"]["tlc_daily_zone_v1"]["official_t07_product"])
        evidence_catalogue = read_json(EVIDENCE / "product_catalog.json")
        self.assertEqual(evidence_catalogue["products"].keys(), catalogue["products"].keys())

    def test_every_product_has_version_and_complete_metadata(self) -> None:
        require_published(self)
        catalogue = read_json(PRODUCTS / "product_catalog.json")
        required_keys = {
            "product_name", "version", "official_t07_product", "status", "layer",
            "engine", "contract", "grain", "business_key", "units", "schema",
            "source_provenance", "lineage", "created_at_utc", "record_count",
            "storage", "quality_validation", "known_limitations",
            "consumer_read_instructions", "published_at_utc",
        }
        for name in OFFICIAL_PRODUCTS:
            metadata = catalogue["products"][name]
            self.assertTrue(required_keys <= set(metadata), name)
            self.assertEqual(metadata["product_name"], name)
            self.assertEqual(metadata["version"], "1.0.0")
            self.assertIs(metadata["official_t07_product"], True)
            self.assertEqual(metadata["status"], "published_and_verified")
            self.assertEqual(metadata["record_count"], EXPECTED_COUNTS[name])
            self.assertTrue(metadata["business_key"], name)
            self.assertTrue(metadata["units"], name)
            self.assertTrue(metadata["source_provenance"], name)
            self.assertTrue(metadata["lineage"], name)
            self.assertTrue(metadata["known_limitations"], name)
            self.assertTrue(metadata["created_at_utc"], name)
            self.assertTrue(metadata["schema"]["columns"], name)
            storage = metadata["storage"]
            self.assertEqual(storage["hdfs_path"], f"/gold/products/{name}")
            self.assertEqual(storage["format"], "Parquet")
            self.assertEqual(len(storage["sha256"]), 64)
            self.assertTrue(storage["files"], name)
            quality = metadata["quality_validation"]
            self.assertEqual(quality["status"], "passed", name)
            self.assertTrue(quality["independent_hdfs_readback"])
            self.assertEqual(quality["failed_checks"], [])
            self.assertTrue(quality["contract_validation"]["passed"], name)
            self.assertEqual(quality["contract_validation"]["rows_checked"], EXPECTED_COUNTS[name])
            self.assertEqual(quality["contract_validation"]["rows_failed"], 0)
            self.assertEqual(
                quality["business_rule_checks_passed"],
                quality["business_rule_checks_total"],
            )
            instructions = metadata["consumer_read_instructions"]
            self.assertIn("hdfs_uri", instructions)
            self.assertIn("pyarrow_example", instructions)
            self.assertTrue(instructions["consumer_notes"])
            local_metadata = read_json(PRODUCTS / "metadata" / f"{name}.json")
            self.assertEqual(local_metadata["product_name"], name)

    def test_each_metadata_schema_matches_contract(self) -> None:
        require_published(self)
        catalogue = read_json(PRODUCTS / "product_catalog.json")
        for name in OFFICIAL_PRODUCTS:
            contract = read_json(CONTRACTS / f"{name}.schema.json")
            columns = {col["name"] for col in catalogue["products"][name]["schema"]["columns"]}
            self.assertEqual(columns, set(contract["properties"]), name)
            self.assertEqual(
                set(catalogue["products"][name]["schema"]["required_fields"]),
                set(contract["required"]),
                name,
            )
            # Schema evidence copy is identical to the authoritative contract.
            schema_copy = EVIDENCE / "schemas" / f"{name}.schema.json"
            self.assertTrue(schema_copy.is_file(), name)
            self.assertEqual(read_json(schema_copy), contract, name)
            self.assertTrue((EVIDENCE / "reports" / f"{name}_report.json").is_file(), name)
            self.assertTrue((EVIDENCE / "metadata" / f"{name}.json").is_file(), name)

    def test_contract_validation_evidence_passes(self) -> None:
        require_published(self)
        validation = read_json(EVIDENCE / "contract_validation.json")
        self.assertTrue(validation["all_passed"])
        self.assertEqual(set(validation["results"]), set(OFFICIAL_PRODUCTS))
        for name in OFFICIAL_PRODUCTS:
            result = validation["results"][name]
            self.assertTrue(result["passed"], name)
            self.assertEqual(result["rows_checked"], EXPECTED_COUNTS[name])
            self.assertEqual(result["rows_failed"], 0)
            self.assertTrue(result["readback_verified"], name)


class PublishedReadbackTests(unittest.TestCase):
    """AC07: fresh HDFS read-back evidence and actual Parquet readability."""

    def test_readback_verification_all_passed_with_hdfs_paths(self) -> None:
        require_published(self)
        readback = read_json(EVIDENCE / "product_readback_verification.json")
        self.assertTrue(readback["all_passed"])
        self.assertEqual(readback["passed_count"], 4)
        self.assertEqual(readback["products_checked"], OFFICIAL_PRODUCTS)
        for name in OFFICIAL_PRODUCTS:
            result = readback["products"][name]
            self.assertTrue(result["passed"], name)
            self.assertEqual(result["failed_checks"], [], name)
            self.assertEqual(result["hdfs_path"], f"/gold/products/{name}")
            self.assertEqual(result["record_count"], EXPECTED_COUNTS[name])
            self.assertGreater(result["storage"]["total_bytes"], 0)
            for file_info in result["storage"]["files"]:
                self.assertRegex(file_info["sha256"], r"^[0-9a-f]{64}$")

    def test_actual_parquet_files_are_readable_and_match_counts(self) -> None:
        require_published(self)
        for name in OFFICIAL_PRODUCTS:
            table = product_table(name)
            self.assertIsNotNone(table, name)
            self.assertEqual(table.num_rows, EXPECTED_COUNTS[name], name)
            self.assertGreater(len(table.column_names), 0, name)

    def test_checksums_match_actual_readback_copies(self) -> None:
        require_published(self)
        checksums = read_json(EVIDENCE / "checksums.json")
        for name in OFFICIAL_PRODUCTS:
            product_files = checksums["products"][name]["files"]
            actual = sorted(p for p in (READBACK / name).rglob("*") if p.is_file())
            self.assertEqual(len(product_files), len(actual), name)
            for item in product_files:
                path = READBACK / name / item["relative_path"]
                self.assertTrue(path.is_file(), f"{name}/{item['relative_path']}")
                self.assertEqual(path.stat().st_size, item["size_bytes"], name)
                self.assertEqual(sha256_file(path), item["sha256"], name)
        staging = checksums["streaming_staging_source"]
        self.assertTrue(staging["preserved"])
        self.assertEqual(staging["sha256_pre_publication"], EXPECTED_STAGING_SHA256)
        self.assertEqual(staging["sha256_post_publication"], EXPECTED_STAGING_SHA256)
        self.assertEqual(staging["published_product_sha256"], EXPECTED_STAGING_SHA256)

    def test_hourly_product_contract_and_values(self) -> None:
        require_published(self)
        table = product_table("traffic_hourly_v1")
        rows = table.to_pylist()
        keys = {(row["road_id"], row["window_start_utc"]) for row in rows}
        self.assertEqual(len(keys), len(rows))
        for row in rows:
            self.assertEqual(row["road_id"], "I94-WB")
            self.assertEqual(row["product_version"], "1.0.0")
            self.assertEqual(row["traffic_unit"], "vehicles_per_hour")
            self.assertIsNone(row["average_speed_kmh"])
            self.assertIsNotNone(row["window_start_utc"])
            self.assertIsNotNone(row["traffic_volume_total"])
            self.assertIsNotNone(row["observation_count"])
        self.assertGreater(sum(row["traffic_volume_total"] for row in rows), 0)
        self.assertGreater(sum(row["observation_count"] for row in rows), 0)

    def test_features_product_contract_and_time_safety(self) -> None:
        require_published(self)
        table = product_table("traffic_features_v1")
        rows = table.to_pylist()
        keys = {(row["road_id"], row["window_start_utc"]) for row in rows}
        self.assertEqual(len(keys), len(rows))
        splits = {row["temporal_split"] for row in rows}
        self.assertEqual(splits, {"train", "test"})
        self.assertEqual(sum(1 for row in rows if row["temporal_split"] == "train"), 32_128)
        self.assertEqual(sum(1 for row in rows if row["temporal_split"] == "test"), 8_437)
        for row in rows:
            self.assertEqual(row["product_version"], "1.0.0")
            self.assertIn(row["traffic_volume_category"], {"low", "medium", "high"})
            self.assertIsNotNone(row["traffic_volume_target"])
            self.assertIsNotNone(row["window_start_utc"])
            if row["lag_1_hour_volume"] is not None:
                self.assertIs(row["lag_1_hour_available"], True)
            if row["lag_1_hour_available"] is False:
                self.assertIsNone(row["lag_1_hour_volume"])
            self.assertTrue(row["target_definition"])
            self.assertIn("2017-10-13T14:00:00+00:00", row["temporal_split_note"])

    def test_road_image_manifest_is_metadata_only_and_label_verified(self) -> None:
        require_published(self)
        table = product_table("road_image_manifest_v1")
        rows = table.to_pylist()
        self.assertEqual(len(rows), 7_481)
        self.assertEqual(len({row["image_id"] for row in rows}), 7_481)
        self.assertEqual(sorted(row["image_id"] for row in rows), [f"{i:06d}" for i in range(7_481)])
        for row in rows:
            self.assertIs(row["image_available"], False)
            self.assertIs(row["label_available"], True)
            self.assertIsNone(row["file_size_bytes"])
            self.assertIsNone(row["sha256"])
            self.assertRegex(row["label_sha256"], r"^[0-9a-f]{64}$")
            self.assertEqual(row["product_version"], "1.0.0")
        self.assertEqual(sum(row["object_count"] for row in rows), 51_865)
        total_objects = read_json(EVIDENCE / "kitti_limitations.json")["total_objects"]
        self.assertEqual(total_objects, 51_865)
        # Verify a sample of label digests against the acquired label files.
        label_dir = PROJECT_ROOT / "data" / "raw" / "kitti" / "label_2"
        for row in rows[::500]:
            label_path = label_dir / f"{row['image_id']}.txt"
            self.assertTrue(label_path.is_file(), label_path)
            self.assertEqual(sha256_file(label_path), row["label_sha256"], row["image_id"])

    def test_window_metrics_contract_values_and_guarantee(self) -> None:
        require_published(self)
        table = product_table("traffic_window_metrics_v1")
        rows = table.to_pylist()
        self.assertEqual(len(rows), 13_000)
        keys = {(row["road_id"], row["window_start_utc"]) for row in rows}
        self.assertEqual(len(keys), len(rows))
        self.assertEqual(sum(row["event_count"] for row in rows), 13_000)
        self.assertEqual(sum(row["traffic_count_total"] for row in rows), 42_529_890)
        starts = [row["window_start_utc"] for row in rows]
        ends = [row["window_end_utc"] for row in rows]
        self.assertEqual(min(starts), "2012-10-02T15:00:00Z")
        self.assertEqual(max(starts), "2014-06-08T03:00:00Z")
        self.assertEqual(max(ends), "2014-06-08T03:05:00Z")
        self.assertNotIn("2014-06-08T04:00:00Z", set(starts))
        for row in rows:
            self.assertEqual(row["road_id"], "I94-WB")
            self.assertEqual(row["delivery_guarantee"], "at_least_once_kafka_sink")
            self.assertEqual(row["engine_status"], "live_flink")
            self.assertEqual(row["source_label"], "historical_source_replay")
            self.assertEqual(row["product_version"], "1.0.0")
            self.assertIsNone(row["late_event_count"])
            self.assertNotIn("exactly_once", json.dumps(row))
            self.assertEqual(row["traffic_count_total"] >= 0, True)

    def test_lineage_covers_all_products(self) -> None:
        require_published(self)
        lineage = read_json(EVIDENCE / "lineage.json")
        for name in OFFICIAL_PRODUCTS:
            self.assertIn(name, lineage["products"])
            entry = lineage["products"][name]
            self.assertTrue(entry["source_provenance"])
            self.assertTrue(entry["lineage"])
            self.assertTrue(entry["business_key"])
        hourly_edge = lineage["products"]["traffic_hourly_v1"]["lineage"]
        self.assertTrue(any("uci_traffic_clean" in edge["from"] for edge in hourly_edge))
        feature_edges = lineage["products"]["traffic_features_v1"]["lineage"]
        self.assertTrue(any("traffic_hourly_v1" in edge["from"] for edge in feature_edges))


class PublicationPreservationTests(unittest.TestCase):
    """AC07: no accidental overwrite; verified sources preserved."""

    def test_batch_products_and_staging_unchanged_from_baseline(self) -> None:
        require_published(self)
        preservation = read_json(EVIDENCE / "baseline_preservation.json")
        for name, expected_sha in (
            ("traffic_hourly_v1", EXPECTED_HOURLY_DATASET_SHA),
            ("traffic_features_v1", EXPECTED_FEATURES_DATASET_SHA),
        ):
            self.assertTrue(preservation[name]["unchanged"], name)
            self.assertEqual(preservation[name]["baseline_content_sha256"], expected_sha)
        staging = preservation["traffic_window_metrics_v1_staging"]
        self.assertTrue(staging["unchanged"])
        self.assertEqual(staging["baseline_sha256"], EXPECTED_STAGING_SHA256)
        self.assertEqual(staging["pre_publication_sha256"], EXPECTED_STAGING_SHA256)
        self.assertEqual(staging["post_publication_sha256"], EXPECTED_STAGING_SHA256)
        self.assertTrue(preservation.get("tlc_daily_zone_v1", {}).get("unchanged", True))

    def test_publication_log_records_first_publish_and_idempotent_rerun(self) -> None:
        require_published(self)
        events = [
            json.loads(line)
            for line in (EVIDENCE / "publication_log.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        actions = {}
        for event in events:
            if event.get("event") == "product_publication":
                actions.setdefault(event["product"], []).append(event["action"])
        for name in ("road_image_manifest_v1", "traffic_window_metrics_v1"):
            self.assertIn("publish_new", actions.get(name, []), name)
            self.assertIn("unchanged_existing_identical", actions.get(name, []), name)
            # No silent overwrite of an existing product may ever be recorded.
            self.assertNotIn("archive_existing_and_replace", actions.get(name, []), name)
        finished = [event for event in events if event.get("event") == "run_finished"]
        self.assertTrue(finished)
        self.assertTrue(finished[-1]["all_passed"])
        self.assertEqual(set(finished[-1]["passed_products"]), set(OFFICIAL_PRODUCTS))
        self.assertEqual(finished[-1]["failed_products"], [])

    def test_hdfs_listing_and_fsck_cover_products_and_catalog(self) -> None:
        require_published(self)
        listing_path = EVIDENCE / "hdfs_gold_products_listing.txt"
        listing = listing_path.read_text(encoding="utf-8", errors="replace")
        for name in OFFICIAL_PRODUCTS:
            self.assertIn(f"/gold/products/{name}", listing)
            self.assertIn(f"/gold/products/{name}/_SUCCESS", listing)
        for catalog_file in (
            "product_catalog.json",
            "contract_validation.json",
            "product_readback_verification.json",
        ):
            self.assertIn(f"/gold/products/_catalog/{catalog_file}", listing)
        for name in OFFICIAL_PRODUCTS:
            self.assertIn(f"/gold/products/_catalog/{name}.json", listing)
        fsck = (EVIDENCE / "hdfs_gold_products_fsck.txt").read_text(encoding="utf-8", errors="replace")
        self.assertIn("Status: HEALTHY", fsck)

    def test_documentation_catalogue_is_generated_and_complete(self) -> None:
        require_published(self)
        catalogue_md = (PROJECT_ROOT / "docs" / "DATA_PRODUCT_CATALOGUE.md").read_text(encoding="utf-8")
        products_md = (PROJECT_ROOT / "docs" / "DATA_PRODUCTS.md").read_text(encoding="utf-8")
        for name in OFFICIAL_PRODUCTS:
            self.assertIn(name, catalogue_md)
            self.assertIn(name, products_md)
        self.assertIn("tlc_daily_zone_v1", catalogue_md)
        self.assertIn("Safe replacement procedure", catalogue_md)
        self.assertIn("at-least-once", catalogue_md)
        self.assertIn("at-least-once", products_md)
        self.assertIn("metadata-only", catalogue_md.lower())


class AcceptanceCheckTests(unittest.TestCase):
    """AC07 acceptance status requires real read-back evidence."""

    def test_acceptance_products_check_is_verified(self) -> None:
        require_published(self)
        from src.quality.acceptance import check_products

        result = check_products()
        self.assertEqual(result["status"], "verified", result)
        self.assertIn("4/4", result["note"])
        self.assertIn("evidence/AC07/product_readback_verification.json", result["evidence"])


if __name__ == "__main__":
    unittest.main()
