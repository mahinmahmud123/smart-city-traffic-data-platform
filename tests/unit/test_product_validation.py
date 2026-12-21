"""Unit tests for the JSON-contract product validator."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from src.products.validate import validate_instance, validate_rows


class ValidatorTypeTests(unittest.TestCase):
    """The validator supports the schema keywords used by the contracts."""

    def test_root_object_schema_is_supported(self) -> None:
        schema = {"type": "object", "required": ["name"], "properties": {"name": {"type": "string"}}}
        self.assertEqual(validate_instance({"name": "ok"}, schema), [])
        errors = validate_instance({"name": 123}, schema)
        self.assertTrue(any("expected string" in error for error in errors))

    def test_nested_object_and_array_are_supported(self) -> None:
        schema = {
            "type": "object",
            "properties": {
                "meta": {"type": "object", "required": ["source"]},
                "tags": {"type": "array"},
            },
        }
        self.assertEqual(validate_instance({"meta": {"source": "uci"}, "tags": ["a"]}, schema), [])
        errors = validate_instance({"meta": "not-an-object"}, schema)
        self.assertTrue(any("expected object" in error for error in errors))

    def test_parquet_datetime_is_normalized_for_string_contracts(self) -> None:
        schema = {
            "type": "object",
            "additionalProperties": False,
            "required": ["window_start_utc"],
            "properties": {"window_start_utc": {"type": "string", "format": "date-time"}},
        }
        with tempfile.TemporaryDirectory() as directory:
            schema_path = Path(directory) / "schema.json"
            schema_path.write_text(json.dumps(schema), encoding="utf-8")
            result = validate_rows(
                [{"window_start_utc": datetime(2024, 1, 1, 12, 0)}], schema_path, limit=None
            )
        self.assertTrue(result["passed"], result)
        self.assertEqual(result["rows_checked"], 1)


if __name__ == "__main__":
    unittest.main()
