"""Lightweight validation of the published products against their JSON contracts.

Only the JSON-Schema keywords actually used by this project's contracts are
implemented, which keeps the validator dependency-free and auditable:

* ``type`` (including ``["integer", "null"]`` unions)
* ``required`` / ``properties`` / ``additionalProperties``
* ``enum`` / ``const``
* ``minimum`` / ``maximum``
* ``pattern`` / ``minLength``

The authoritative schema files live in ``contracts/`` and are also published as
human-readable tables in ``docs/DATA_CONTRACTS.md``.
"""

from __future__ import annotations

import json
import math
import re
from datetime import date, datetime, time, timezone
from pathlib import Path
from typing import Any, Iterable

TYPE_CHECKS = {
    "string": lambda value: isinstance(value, str),
    "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "number": lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
    "boolean": lambda value: isinstance(value, bool),
    "null": lambda value: value is None,
    "object": lambda value: isinstance(value, dict),
    "array": lambda value: isinstance(value, list),
}


def _normalize_json_values(value: Any) -> Any:
    """Convert Parquet/Python temporal values into JSON-serialisable strings.

    Contracts describe a JSON representation, while Parquet read-back returns
    ``datetime``/``date`` objects. Normalising before validation keeps the
    contract checks identical for both representations.
    """
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _normalize_json_values(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalize_json_values(item) for item in value]
    return value


def load_schema(path: Path) -> dict[str, Any]:
    """Load a contract schema from disk.

    Raises:
        FileNotFoundError: If the schema is missing.
        ValueError: If the document is not a JSON object.
    """
    with path.open("r", encoding="utf-8") as stream:
        document = json.load(stream)
    if not isinstance(document, dict):
        raise ValueError(f"Contract root must be an object: {path}")
    return document


def _check_type(value: Any, expected: Any, path: str) -> list[str]:
    """Validate the ``type`` keyword, including nullable unions."""
    if isinstance(expected, list):
        if not any(_check_type(value, single, path) == [] for single in expected):
            return [f"{path}: expected one of types {expected}, got {type(value).__name__}"]
        return []
    checker = TYPE_CHECKS.get(expected)
    if checker is None:
        return [f"{path}: unsupported schema type {expected!r}"]
    if expected in {"number", "integer"} and isinstance(value, float) and math.isnan(value):
        return [f"{path}: NaN is not a valid {expected}"]
    if not checker(value):
        return [f"{path}: expected {expected}, got {type(value).__name__}"]
    return []


def _is_rfc3339_datetime(value: str) -> bool:
    """Return True when ``value`` is an ISO-8601 date-time with a timezone."""
    candidate = value[:-1] + "+00:00" if value.endswith(("Z", "z")) else value
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        return False
    return parsed.tzinfo is not None


def validate_instance(instance: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Return a list of contract violations for one instance."""
    errors: list[str] = []
    if "type" in schema:
        errors.extend(_check_type(instance, schema["type"], path))
        if errors:
            return errors

    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected constant {schema['const']!r}, got {instance!r}")
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: {instance!r} is not one of {schema['enum']}")

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < int(schema["minLength"]):
            errors.append(f"{path}: string shorter than {schema['minLength']}")
        if "pattern" in schema and not re.search(str(schema["pattern"]), instance):
            errors.append(f"{path}: {instance!r} does not match {schema['pattern']}")
        if schema.get("format") == "date-time" and not _is_rfc3339_datetime(instance):
            errors.append(f"{path}: {instance!r} is not an RFC 3339 date-time")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: {instance} below minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: {instance} above maximum {schema['maximum']}")

    if isinstance(instance, dict):
        properties = schema.get("properties", {})
        for name in schema.get("required", []):
            if name not in instance:
                errors.append(f"{path}: missing required property {name!r}")
        if schema.get("additionalProperties") is False:
            extra = sorted(set(instance) - set(properties))
            for name in extra:
                errors.append(f"{path}: unexpected property {name!r}")
        for name, subschema in properties.items():
            if name in instance:
                errors.extend(validate_instance(instance[name], subschema, f"{path}.{name}"))
    return errors


def validate_rows(
    rows: Iterable[dict[str, Any]],
    schema_path: Path,
    *,
    limit: int | None = 1000,
) -> dict[str, Any]:
    """Validate up to ``limit`` rows and return a compact evidence document."""
    schema = load_schema(schema_path)
    checked = 0
    failures: list[dict[str, Any]] = []
    for row in rows:
        if limit is not None and checked >= limit:
            break
        checked += 1
        errors = validate_instance(_normalize_json_values(row), schema, "$")
        if errors:
            failures.append({"row_index": checked - 1, "errors": errors[:20]})
    return {
        "contract": schema.get("title"),
        "contract_file": schema_path.name,
        "rows_checked": checked,
        "rows_failed": len(failures),
        "passed": not failures,
        "failures": failures[:50],
    }


def validate_parquet(path: Path, schema_path: Path, limit: int | None = 1000) -> dict[str, Any]:
    """Validate a Parquet file (or one part of a dataset) against a contract."""
    import pyarrow.parquet as pq

    table = pq.read_table(path)
    rows = table.slice(0, limit).to_pylist() if limit else table.to_pylist()
    result = validate_rows(rows, schema_path, limit=None)
    result["source_path"] = str(path)
    result["source_rows_total"] = table.num_rows
    result["source_columns"] = table.column_names
    return result
