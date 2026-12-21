"""Unit tests for T07 publication decisions, manifests, and contract rules."""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

import pyarrow.parquet as pq

from src.products.publish import (
    PROJECT_ROOT,
    PublicationConflictError,
    decide_publication,
    local_manifest,
    publish_image_manifest,
)
from src.products.validate import validate_rows


class PublicationDecisionTests(unittest.TestCase):
    """Idempotent publication must never overwrite silently."""

    def _manifest(self, temp: Path, name: str, payload: bytes) -> dict:
        directory = temp / name
        directory.mkdir()
        (directory / "part.parquet").write_bytes(payload)
        (directory / "_SUCCESS").write_bytes(b"")
        return local_manifest(directory)

    def test_new_product_is_published(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            incoming = self._manifest(root, "incoming", b"one")
            self.assertEqual(decide_publication(None, incoming), "publish_new")

    def test_identical_existing_product_is_left_untouched(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            existing = self._manifest(root, "existing", b"same")
            incoming = self._manifest(root, "incoming", b"same")
            self.assertEqual(
                decide_publication(existing, incoming), "unchanged_existing_identical"
            )

    def test_differing_existing_product_is_refused_without_explicit_replace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            existing = self._manifest(root, "existing", b"old")
            incoming = self._manifest(root, "incoming", b"new")
            with self.assertRaises(PublicationConflictError):
                decide_publication(existing, incoming)

    def test_differing_existing_product_requires_archive_and_replace_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            existing = self._manifest(root, "existing", b"old")
            incoming = self._manifest(root, "incoming", b"new")
            self.assertEqual(
                decide_publication(existing, incoming, replace_existing=True),
                "archive_existing_and_replace",
            )

    def test_local_manifest_detects_byte_change(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = self._manifest(root, "a", b"one")
            second = self._manifest(root, "b", b"two")
            self.assertNotEqual(first["content_sha256"], second["content_sha256"])


class ImageManifestBuilderTests(unittest.TestCase):
    """The KITTI manifest builder emits typed, truthful metadata-only rows."""

    def test_builds_typed_parquet_with_null_unavailable_image_fields(self) -> None:
        fieldnames = [
            "image_id", "image_path_relative", "label_path_relative", "file_size_bytes",
            "image_format", "origin", "license_note", "split", "image_available",
            "label_available", "sha256", "label_sha256", "object_count",
            "object_classes", "product_version",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.csv"
            with source.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerow({
                    "image_id": "7",
                    "image_path_relative": "image_2/000007.png",
                    "label_path_relative": "label_2/000007.txt",
                    "file_size_bytes": "",
                    "image_format": "png",
                    "origin": "kitti_object_detection",
                    "license_note": "research use only; no image pixels redistributed",
                    "split": "train",
                    "image_available": "False",
                    "label_available": "True",
                    "sha256": "",
                    "label_sha256": "a" * 64,
                    "object_count": "2",
                    "object_classes": "Car|Pedestrian",
                    "product_version": "1.0.0",
                })
            destination = root / "road_image_manifest_v1.parquet"
            result = publish_image_manifest(source, destination)
            table = pq.read_table(destination)
            row = table.to_pylist()[0]
            schema_path = PROJECT_ROOT / "contracts" / "road_image_manifest_v1.schema.json"
            validation = validate_rows(table.to_pylist(), schema_path, limit=None)
            self.assertTrue(validation["passed"], validation)
            self.assertEqual(result["rows"], 1)
            self.assertEqual(row["image_id"], "000007")
            self.assertIs(row["image_available"], False)
            self.assertIs(row["label_available"], True)
            self.assertIsNone(row["file_size_bytes"])
            self.assertIsNone(row["sha256"])
            self.assertEqual(str(table.schema.field("file_size_bytes").type), "int64")
            self.assertEqual(str(table.schema.field("image_available").type), "bool")


class DateTimeFormatValidationTests(unittest.TestCase):
    """The contract validator enforces RFC 3339 date-time strings when declared."""

    def test_datetime_format_rejects_string_without_timezone(self) -> None:
        schema = {
            "type": "object",
            "required": ["window_start_utc"],
            "properties": {
                "window_start_utc": {"type": "string", "format": "date-time"}
            },
        }
        import json

        with tempfile.TemporaryDirectory() as tmp:
            schema_path = Path(tmp) / "schema.json"
            schema_path.write_text(json.dumps(schema), encoding="utf-8")
            bad = validate_rows(
                [{"window_start_utc": "2024-01-01T00:00:00"}], schema_path, limit=None
            )
            good = validate_rows(
                [{"window_start_utc": "2024-01-01T00:00:00Z"}], schema_path, limit=None
            )
        self.assertFalse(bad["passed"])
        self.assertTrue(good["passed"], good)


if __name__ == "__main__":
    unittest.main()
