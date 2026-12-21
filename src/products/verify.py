"""Independent contract and business-rule verification for the T07 products.

Every function in this module consumes a PyArrow table read back from an actual
HDFS download. No producer in-memory value is trusted as evidence.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from src.products.validate import validate_rows

EXPECTED_COUNTS = {
    "traffic_hourly_v1": 40_565,
    "traffic_features_v1": 40_565,
    "road_image_manifest_v1": 7_481,
    "traffic_window_metrics_v1": 13_000,
}
EXPECTED_WINDOW_SUM_EVENT_COUNT = 13_000
EXPECTED_WINDOW_SUM_TRAFFIC_COUNT = 42_529_890
EXPECTED_WINDOW_RANGE = ("2012-10-02T15:00:00Z", "2014-06-08T03:00:00Z")
EXPECTED_OPEN_TAIL_WINDOW = "2014-06-08T04:00:00Z"
EXPECTED_HOURLY_ROAD = "I94-WB"
EXPECTED_STREAMING_ROAD = "I94-WB"
EXPECTED_KITTI_TOTAL_OBJECTS = 51_865


def parse_utc(value: Any) -> datetime:
    """Parse an ISO string or datetime into an aware UTC datetime."""
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        candidate = value.strip()
        if candidate.endswith(("Z", "z")):
            candidate = candidate[:-1] + "+00:00"
        parsed = datetime.fromisoformat(candidate)
    else:
        raise ValueError(f"Unsupported timestamp value: {value!r}")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def iso_utc(value: Any, *, timespec: str = "seconds") -> str:
    """Render an ISO-8601 UTC timestamp with the ``Z`` suffix."""
    return parse_utc(value).isoformat(timespec=timespec).replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    """Return the SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _check(checks: dict[str, Any], name: str, passed: bool, observed: Any, expected: Any = None) -> None:
    payload: dict[str, Any] = {"passed": bool(passed), "observed": observed}
    if expected is not None:
        payload["expected"] = expected
    checks[name] = payload


def _arrow_schema(table: Any) -> list[dict[str, Any]]:
    return [{"name": field.name, "parquet_type": str(field.type), "nullable": field.nullable} for field in table.schema]


def _finish(
    *,
    contract: dict[str, Any],
    checks: dict[str, Any],
    metrics: dict[str, Any],
    record_count: int,
    schema: list[dict[str, Any]],
) -> dict[str, Any]:
    contract_ok = bool(contract.get("passed")) and contract.get("rows_checked") == record_count
    checks_ok = all(item.get("passed") is True for item in checks.values())
    failed = [name for name, item in checks.items() if item.get("passed") is not True]
    if not contract_ok:
        failed.insert(0, "contract_validation")
    return {
        "passed": bool(contract_ok and checks_ok),
        "record_count": record_count,
        "schema": schema,
        "contract_validation": contract,
        "checks": checks,
        "failed_checks": failed,
        "metrics": metrics,
    }


def verify_hourly(
    table: Any,
    schema_path: Path,
    context: dict[str, Any],
) -> tuple[dict[str, Any], dict[tuple[str, str], int]]:
    """Verify ``traffic_hourly_v1`` and return a key -> volume index."""
    rows = table.to_pylist()
    contract = validate_rows(rows, schema_path, limit=None)
    schema = _arrow_schema(table)
    checks: dict[str, Any] = {}
    expected_count = context.get("expected_count", EXPECTED_COUNTS["traffic_hourly_v1"])

    required_non_null = [
        "road_id", "road_name", "district", "direction", "window_start_utc",
        "traffic_volume_total", "observation_count", "traffic_unit", "source_id",
        "source_license", "source_timezone", "product_version",
    ]
    null_counts: Counter[str] = Counter()
    keys: set[tuple[str, str]] = set()
    duplicates = 0
    index: dict[tuple[str, str], int] = {}
    timestamps: list[datetime] = []
    roads: set[str] = set()
    directions: set[str] = set()
    units: set[str] = set()
    source_ids: set[str] = set()
    versions: set[str] = set()
    min_volume: int | None = None
    max_volume: int | None = None
    min_observations: int | None = None
    speed_non_null = 0
    misaligned = 0
    negative_volume = 0
    nonpositive_observations = 0

    for row in rows:
        for field in required_non_null:
            if row.get(field) is None:
                null_counts[field] += 1
        dt = parse_utc(row["window_start_utc"])
        timestamps.append(dt)
        if dt.minute or dt.second or dt.microsecond:
            misaligned += 1
        key = (str(row["road_id"]), iso_utc(dt))
        if key in keys:
            duplicates += 1
        keys.add(key)
        volume = int(row["traffic_volume_total"])
        index[key] = volume
        min_volume = volume if min_volume is None else min(min_volume, volume)
        max_volume = volume if max_volume is None else max(max_volume, volume)
        if volume < 0:
            negative_volume += 1
        observations = int(row["observation_count"])
        min_observations = observations if min_observations is None else min(min_observations, observations)
        if observations < 1:
            nonpositive_observations += 1
        if row.get("average_speed_kmh") is not None:
            speed_non_null += 1
        roads.add(str(row["road_id"]))
        directions.add(str(row["direction"]))
        units.add(str(row["traffic_unit"]))
        source_ids.add(str(row["source_id"]))
        versions.add(str(row["product_version"]))

    _check(checks, "record_count", len(rows) == expected_count, len(rows), expected_count)
    _check(checks, "business_key_unique_road_id_window_start_utc", duplicates == 0 and len(keys) == len(rows), {"duplicates": duplicates, "unique_keys": len(keys)})
    _check(checks, "required_fields_non_null", sum(null_counts.values()) == 0, dict(null_counts))
    _check(checks, "direction_westbound_only", directions == {"westbound"}, sorted(directions), ["westbound"])
    _check(checks, "road_is_single_i94_westbound_segment", roads == {EXPECTED_HOURLY_ROAD}, sorted(roads), [EXPECTED_HOURLY_ROAD])
    _check(checks, "traffic_unit_constant", units == {"vehicles_per_hour"}, sorted(units), ["vehicles_per_hour"])
    _check(checks, "source_id_constant", source_ids == {"uci_metro_traffic"}, sorted(source_ids), ["uci_metro_traffic"])
    _check(checks, "product_version_1_0_0", versions == {"1.0.0"}, sorted(versions), ["1.0.0"])
    _check(checks, "average_speed_kmh_null_because_source_has_no_speed", speed_non_null == 0, speed_non_null, 0)
    _check(checks, "window_start_utc_hour_aligned", misaligned == 0, misaligned, 0)
    _check(checks, "traffic_volume_non_negative", negative_volume == 0, {"negative_rows": negative_volume, "min": min_volume, "max": max_volume})
    _check(checks, "observation_count_at_least_one", nonpositive_observations == 0, {"nonpositive_rows": nonpositive_observations, "min": min_observations})
    if timestamps:
        _check(checks, "non_empty_timestamp_range", True, {"min": iso_utc(min(timestamps)), "max": iso_utc(max(timestamps))})

    summary = context.get("spark_summary") or {}
    uci = summary.get("uci") or {}
    expected_hourly = uci.get("hourly_rows")
    fingerprint_rows = ((summary.get("fingerprints") or {}).get("traffic_hourly") or {}).get("rows")
    _check(
        checks,
        "lineage_count_matches_spark_batch_summary",
        expected_hourly == len(rows) and (fingerprint_rows is None or fingerprint_rows == len(rows)),
        {"spark_summary_hourly_rows": expected_hourly, "spark_fingerprint_rows": fingerprint_rows, "readback_rows": len(rows)},
    )
    lineage_edges = context.get("lineage_edges") or []
    edge_present = any(
        edge.get("from") == "uci_traffic_clean" and edge.get("to") == "traffic_hourly_v1"
        for edge in lineage_edges
    )
    _check(checks, "lineage_edge_uci_silver_to_product_recorded", edge_present, {"uci_traffic_clean->traffic_hourly_v1": edge_present})

    metrics = {
        "row_count": len(rows),
        "distinct_business_keys": len(keys),
        "min_window_start_utc": iso_utc(min(timestamps)) if timestamps else None,
        "max_window_start_utc": iso_utc(max(timestamps)) if timestamps else None,
        "min_traffic_volume_total": min_volume,
        "max_traffic_volume_total": max_volume,
        "min_observation_count": min_observations,
        "average_speed_kmh_non_null_rows": speed_non_null,
        "roads": sorted(roads),
        "directions": sorted(directions),
    }
    return _finish(contract=contract, checks=checks, metrics=metrics, record_count=len(rows), schema=schema), index


def verify_features(
    table: Any,
    schema_path: Path,
    context: dict[str, Any],
    hourly_index: dict[tuple[str, str], int],
) -> dict[str, Any]:
    """Verify ``traffic_features_v1`` including time-safe lag and split rules."""
    rows = table.to_pylist()
    contract = validate_rows(rows, schema_path, limit=None)
    schema = _arrow_schema(table)
    checks: dict[str, Any] = {}
    expected_count = context.get("expected_count", EXPECTED_COUNTS["traffic_features_v1"])

    required_non_null = [
        "road_id", "direction", "window_start_utc", "hour_of_day_utc", "day_of_week_utc",
        "month_utc", "is_weekend_utc", "traffic_volume_category", "traffic_volume_target",
        "lag_1_hour_available", "target_definition", "temporal_split",
        "temporal_split_note", "product_version",
    ]
    null_counts: Counter[str] = Counter()
    keys: set[tuple[str, str]] = set()
    feature_keys: set[tuple[str, str]] = set()
    duplicates = 0
    calendar_mismatches = 0
    category_mismatches = 0
    target_mismatches = 0
    target_missing = 0
    lag_mismatches = 0
    lag_missing_from_hourly = 0
    lag_availability_mismatches = 0
    future_lag_rows = 0
    lag_available_count = 0
    lag_null_count = 0
    definitions: set[str] = set()
    splits: Counter[str] = Counter()
    split_mismatches = 0
    split_notes: set[str] = set()
    cutoffs: set[str] = set()
    directions: set[str] = set()
    feature_roads: set[str] = set()
    versions: set[str] = set()
    train_times: list[datetime] = []
    test_times: list[datetime] = []

    for row in rows:
        for field in required_non_null:
            if row.get(field) is None:
                null_counts[field] += 1
        dt = parse_utc(row["window_start_utc"])
        key = (str(row["road_id"]), iso_utc(dt))
        if key in keys:
            duplicates += 1
        keys.add(key)
        feature_keys.add(key)

        hour = int(row["hour_of_day_utc"])
        dow = int(row["day_of_week_utc"])
        month = int(row["month_utc"])
        is_weekend = bool(row["is_weekend_utc"])
        if (hour, dow, month, is_weekend) != (dt.hour, dt.isoweekday(), dt.month, dt.isoweekday() >= 6):
            calendar_mismatches += 1

        target = int(row["traffic_volume_target"])
        expected_category = "low" if target < 1_000 else ("medium" if target < 3_000 else "high")
        if str(row["traffic_volume_category"]) != expected_category:
            category_mismatches += 1
        if key not in hourly_index:
            target_missing += 1
        elif hourly_index[key] != target:
            target_mismatches += 1

        previous_key = (str(row["road_id"]), iso_utc(dt - timedelta(hours=1)))
        expected_lag = hourly_index.get(previous_key)
        actual_lag = row.get("lag_1_hour_volume")
        actual_available = bool(row["lag_1_hour_available"])
        if actual_lag is None:
            lag_null_count += 1
        else:
            lag_available_count += 1
        if actual_available != (expected_lag is not None):
            lag_availability_mismatches += 1
        if expected_lag is None:
            if actual_lag is not None:
                lag_mismatches += 1
                if actual_lag is not None:
                    lag_missing_from_hourly += 1
        elif actual_lag != expected_lag:
            lag_mismatches += 1
        # A lag for a timestamp other than exactly one hour earlier would be leakage.
        if actual_lag is not None and expected_lag is None:
            future_lag_rows += 1

        definitions.add(str(row["target_definition"]))
        split = str(row["temporal_split"])
        splits[split] += 1
        note = str(row["temporal_split_note"])
        split_notes.add(note)
        match = re.search(r"cutoff\s+(\S+)$", note)
        if not match:
            split_mismatches += 1
            continue
        cutoff_text = match.group(1)
        cutoff = parse_utc(cutoff_text)
        cutoffs.add(iso_utc(cutoff))
        expected_split = "train" if dt < cutoff else "test"
        if split != expected_split:
            split_mismatches += 1
        if split == "train":
            train_times.append(dt)
        elif split == "test":
            test_times.append(dt)
        directions.add(str(row["direction"]))
        feature_roads.add(str(row["road_id"]))
        versions.add(str(row["product_version"]))

    train_count = splits.get("train", 0)
    test_count = splits.get("test", 0)
    chronological_order = bool(train_times and test_times and max(train_times) < min(test_times))
    train_ratio = train_count / len(rows) if rows else 0.0
    summary = context.get("spark_summary") or {}
    uci = summary.get("uci") or {}
    summary_cutoff = uci.get("temporal_split_cutoff_utc")
    summary_cutoff_norm = iso_utc(summary_cutoff) if summary_cutoff else None

    _check(checks, "record_count", len(rows) == expected_count, len(rows), expected_count)
    _check(checks, "business_key_unique_road_id_window_start_utc", duplicates == 0 and len(keys) == len(rows), {"duplicates": duplicates, "unique_keys": len(keys)})
    _check(checks, "required_fields_non_null", sum(null_counts.values()) == 0, dict(null_counts))
    _check(checks, "keys_match_traffic_hourly_v1", feature_keys == set(hourly_index), {"missing_from_features": len(set(hourly_index) - feature_keys), "extra_in_features": len(feature_keys - set(hourly_index))})
    _check(checks, "calendar_fields_match_window_start_utc", calendar_mismatches == 0, calendar_mismatches, 0)
    _check(checks, "volume_category_matches_documented_thresholds", category_mismatches == 0, category_mismatches, 0)
    _check(checks, "target_matches_hourly_volume_on_same_key", target_missing == 0 and target_mismatches == 0, {"missing_keys": target_missing, "value_mismatches": target_mismatches})
    _check(checks, "lag_is_exactly_previous_hour_or_null", lag_mismatches == 0 and lag_missing_from_hourly == 0 and future_lag_rows == 0, {"value_mismatches": lag_mismatches, "future_or_wrong_lag_rows": future_lag_rows, "lag_available_rows": lag_available_count, "lag_null_rows": lag_null_count})
    _check(checks, "lag_1_hour_available_flag_matches_nullability", lag_availability_mismatches == 0, lag_availability_mismatches, 0)
    _check(checks, "target_definition_present", all(bool(item) for item in definitions), sorted(definitions))
    _check(checks, "direction_westbound_only", directions == {"westbound"}, sorted(directions), ["westbound"])
    _check(checks, "product_version_1_0_0", versions == {"1.0.0"}, sorted(versions), ["1.0.0"])
    _check(checks, "temporal_split_values_train_and_test", set(splits) <= {"train", "test"} and train_count > 0 and test_count > 0, dict(splits))
    _check(checks, "temporal_split_chronological_train_before_test", chronological_order, {"max_train": iso_utc(max(train_times)) if train_times else None, "min_test": iso_utc(min(test_times)) if test_times else None})
    _check(checks, "temporal_split_rule_matches_recorded_cutoff", split_mismatches == 0 and len(cutoffs) == 1, {"mismatched_rows": split_mismatches, "cutoffs": sorted(cutoffs)})
    _check(checks, "temporal_split_approximately_80_20", 0.75 <= train_ratio <= 0.85, {"train_count": train_count, "test_count": test_count, "train_ratio": round(train_ratio, 6)})
    _check(checks, "split_cutoff_matches_spark_batch_summary", summary_cutoff_norm is not None and {summary_cutoff_norm} == cutoffs, {"spark_summary_cutoff": summary_cutoff_norm, "product_cutoffs": sorted(cutoffs)})
    edge_present = any(
        edge.get("from") == "traffic_hourly_v1" and edge.get("to") == "traffic_features_v1"
        for edge in (context.get("lineage_edges") or [])
    )
    _check(checks, "lineage_edge_hourly_to_features_recorded", edge_present, {"traffic_hourly_v1->traffic_features_v1": edge_present})
    _check(checks, "lineage_count_matches_spark_batch_summary", uci.get("feature_rows") == len(rows), {"spark_summary_feature_rows": uci.get("feature_rows"), "readback_rows": len(rows)})

    metrics = {
        "row_count": len(rows),
        "distinct_business_keys": len(keys),
        "temporal_split_counts": dict(splits),
        "temporal_split_cutoff_utc": sorted(cutoffs)[0] if len(cutoffs) == 1 else sorted(cutoffs),
        "max_train_window_start_utc": iso_utc(max(train_times)) if train_times else None,
        "min_test_window_start_utc": iso_utc(min(test_times)) if test_times else None,
        "lag_1_hour_available_rows": lag_available_count,
        "lag_1_hour_null_rows": lag_null_count,
        "target_sum": sum(int(row["traffic_volume_target"]) for row in rows),
        "roads": sorted(feature_roads),
        "directions": sorted(directions),
    }
    return _finish(contract=contract, checks=checks, metrics=metrics, record_count=len(rows), schema=schema)


def _bool_from_csv(value: str) -> bool:
    return value.strip().lower() in {"true", "1", "yes"}


def _optional_str(value: str) -> str | None:
    return value if value else None


def verify_road_manifest(
    table: Any,
    schema_path: Path,
    context: dict[str, Any],
) -> dict[str, Any]:
    """Verify the metadata-only KITTI manifest against actual label files."""
    rows = table.to_pylist()
    contract = validate_rows(rows, schema_path, limit=None)
    schema = _arrow_schema(table)
    checks: dict[str, Any] = {}
    expected_count = context.get("expected_count", EXPECTED_COUNTS["road_image_manifest_v1"])
    source_csv: Path = context["source_csv"]
    label_dir: Path = context["label_dir"]
    manifest_doc = context["kitti_manifest_json"]
    if not isinstance(manifest_doc, dict):
        manifest_doc = json.loads(Path(manifest_doc).read_text(encoding="utf-8"))
    archive_path: Path | None = context.get("label_archive")

    source_rows: dict[str, dict[str, str]] = {}
    with source_csv.open("r", encoding="utf-8", newline="") as stream:
        for source_row in csv.DictReader(stream):
            source_rows[source_row["image_id"].zfill(6)] = source_row

    ids: set[str] = set()
    duplicate_ids = 0
    row_by_id: dict[str, dict[str, Any]] = {}
    image_available_false = 0
    label_available_true = 0
    image_size_null = 0
    image_sha_null = 0
    label_sha_present = 0
    pattern_mismatches = 0
    origin_values: set[str] = set()
    version_values: set[str] = set()
    split_values: set[str] = set()
    format_values: set[str] = set()
    source_field_mismatches = 0
    negative_object_count = 0
    total_objects = 0

    for row in rows:
        image_id = str(row["image_id"])
        if image_id in ids:
            duplicate_ids += 1
        ids.add(image_id)
        row_by_id[image_id] = row
        if not re.fullmatch(r"[0-9]{6}", image_id):
            pattern_mismatches += 1
        if row["image_path_relative"] != f"image_2/{image_id}.png" or row["label_path_relative"] != f"label_2/{image_id}.txt":
            pattern_mismatches += 1
        if row["image_available"] is False:
            image_available_false += 1
        if row["label_available"] is True:
            label_available_true += 1
        if row.get("file_size_bytes") is None:
            image_size_null += 1
        if row.get("sha256") is None:
            image_sha_null += 1
        if row.get("label_sha256"):
            label_sha_present += 1
        origin_values.add(str(row["origin"]))
        version_values.add(str(row["product_version"]))
        split_values.add(str(row["split"]))
        format_values.add(str(row.get("image_format")))
        object_count = int(row["object_count"])
        if object_count < 0:
            negative_object_count += 1
        total_objects += object_count

        source = source_rows.get(image_id)
        if source is None:
            source_field_mismatches += 1
            continue
        expected = {
            "image_path_relative": source["image_path_relative"],
            "label_path_relative": source["label_path_relative"],
            "file_size_bytes": int(source["file_size_bytes"]) if source["file_size_bytes"] else None,
            "image_format": source.get("image_format") or None,
            "origin": source["origin"],
            "license_note": source["license_note"],
            "split": source["split"],
            "image_available": _bool_from_csv(source["image_available"]),
            "label_available": _bool_from_csv(source["label_available"]),
            "sha256": _optional_str(source["sha256"]),
            "label_sha256": _optional_str(source["label_sha256"]),
            "object_count": int(source["object_count"]),
            "object_classes": source["object_classes"],
            "product_version": source["product_version"],
        }
        for field, expected_value in expected.items():
            if row.get(field) != expected_value:
                source_field_mismatches += 1

    label_files = sorted(path for path in label_dir.glob("*.txt") if path.is_file())
    expected_label_names = {f"{image_id}.txt" for image_id in row_by_id}
    actual_label_names = {path.name for path in label_files}
    missing_labels = 0
    sha_mismatches = 0
    object_count_mismatches = 0
    class_mismatches = 0
    label_bytes = 0
    for image_id, row in row_by_id.items():
        label_path = label_dir / f"{image_id}.txt"
        if not label_path.is_file():
            missing_labels += 1
            continue
        payload = label_path.read_bytes()
        label_bytes += len(payload)
        if hashlib.sha256(payload).hexdigest() != row.get("label_sha256"):
            sha_mismatches += 1
        lines = [line.strip().split() for line in payload.decode("utf-8", errors="replace").splitlines() if line.strip()]
        if len(lines) != int(row["object_count"]):
            object_count_mismatches += 1
        classes = "|".join(sorted({parts[0] for parts in lines if parts}))
        if classes != str(row.get("object_classes", "")):
            class_mismatches += 1

    coverage = manifest_doc.get("coverage") or {}
    file_entries = {entry.get("file_name"): entry for entry in manifest_doc.get("files", [])}
    source_csv_sha = sha256_file(source_csv)
    source_entry_sha = (file_entries.get("road_image_manifest_source.csv") or {}).get("sha256")
    archive_sha = sha256_file(archive_path) if archive_path and archive_path.is_file() else None
    archive_entry_sha = (file_entries.get("data_object_label_2.zip") or {}).get("sha256")
    image_dir = label_dir.parent / "image_2"
    image_pixels_present = image_dir.is_dir() and any(path.is_file() for path in image_dir.iterdir())

    _check(checks, "record_count", len(rows) == expected_count, len(rows), expected_count)
    _check(checks, "source_csv_row_count_matches", len(source_rows) == len(rows), len(source_rows), len(rows))
    _check(checks, "image_id_unique", duplicate_ids == 0 and len(ids) == len(rows), {"duplicates": duplicate_ids, "unique": len(ids)})
    _check(checks, "image_id_and_path_patterns", pattern_mismatches == 0, pattern_mismatches, 0)
    _check(checks, "image_ids_are_kitti_training_sequence_000000_to_007480", ids == {f"{i:06d}" for i in range(expected_count)}, {"min": min(ids) if ids else None, "max": max(ids) if ids else None})
    _check(checks, "origin_constant_kitti_object_detection", origin_values == {"kitti_object_detection"}, sorted(origin_values))
    _check(checks, "product_version_1_0_0", version_values == {"1.0.0"}, sorted(version_values))
    _check(checks, "split_recorded_as_train", split_values == {"train"}, sorted(split_values))
    _check(checks, "image_format_png", format_values == {"png"}, sorted(format_values))
    _check(checks, "image_available_false_for_every_row", image_available_false == len(rows), {"false_rows": image_available_false, "total_rows": len(rows)})
    _check(checks, "label_available_true_for_every_row", label_available_true == len(rows), {"true_rows": label_available_true, "total_rows": len(rows)})
    _check(checks, "missing_image_size_and_sha_are_null", image_size_null == len(rows) and image_sha_null == len(rows), {"file_size_bytes_null_rows": image_size_null, "sha256_null_rows": image_sha_null})
    _check(checks, "label_sha256_present_for_every_row", label_sha_present == len(rows), label_sha_present, len(rows))
    _check(checks, "labels_exist_for_every_manifest_row", missing_labels == 0 and actual_label_names == expected_label_names, {"missing": missing_labels, "label_files_on_disk": len(label_files), "expected_label_files": len(expected_label_names), "extra_files": len(actual_label_names - expected_label_names)})
    _check(checks, "label_file_sha256_matches_manifest", sha_mismatches == 0 and missing_labels == 0, {"sha_mismatches": sha_mismatches, "labels_checked": len(rows)})
    _check(checks, "label_object_count_and_classes_match_files", object_count_mismatches == 0 and class_mismatches == 0 and negative_object_count == 0, {"object_count_mismatches": object_count_mismatches, "class_mismatches": class_mismatches, "negative_object_count_rows": negative_object_count})
    _check(checks, "total_objects_matches_kitti_manifest", total_objects == EXPECTED_KITTI_TOTAL_OBJECTS and manifest_doc.get("total_objects") == total_objects, {"readback_total_objects": total_objects, "manifest_total_objects": manifest_doc.get("total_objects")})
    _check(checks, "source_csv_fields_equal_parquet_values", source_field_mismatches == 0 and set(row_by_id) == set(source_rows), {"field_mismatches": source_field_mismatches, "source_rows": len(source_rows), "parquet_rows": len(row_by_id)})
    _check(checks, "source_csv_sha256_matches_ingestion_manifest", source_csv_sha == source_entry_sha, {"actual": source_csv_sha, "manifest": source_entry_sha})
    _check(checks, "label_archive_sha256_matches_ingestion_manifest", archive_sha == archive_entry_sha and archive_sha is not None, {"actual": archive_sha, "manifest": archive_entry_sha})
    _check(checks, "kitti_manifest_reports_metadata_only", manifest_doc.get("acquisition_status") == "partial_metadata_only" and manifest_doc.get("image_availability") is False and manifest_doc.get("label_availability") is True, {"acquisition_status": manifest_doc.get("acquisition_status"), "image_availability": manifest_doc.get("image_availability"), "label_availability": manifest_doc.get("label_availability")})
    _check(checks, "kitti_manifest_counts_match", coverage.get("expected_images") == len(rows) and coverage.get("images_downloaded") == 0 and coverage.get("label_files_acquired") == len(rows), {"expected_images": coverage.get("expected_images"), "images_downloaded": coverage.get("images_downloaded"), "label_files_acquired": coverage.get("label_files_acquired")})
    _check(checks, "image_pixels_absent_and_not_claimed", image_pixels_present is False, {"image_2_directory_present": image_pixels_present})

    metrics = {
        "row_count": len(rows),
        "distinct_image_ids": len(ids),
        "image_available_true_rows": len(rows) - image_available_false,
        "image_available_false_rows": image_available_false,
        "label_available_true_rows": label_available_true,
        "label_files_verified": len(rows) - missing_labels,
        "total_objects": total_objects,
        "label_bytes_verified": label_bytes,
        "source_csv_sha256": source_csv_sha,
        "label_archive_sha256": archive_sha,
        "image_files_present": image_pixels_present,
        "images_downloaded": coverage.get("images_downloaded"),
        "kitti_official_page": manifest_doc.get("official_page"),
        "kitti_registration_url": manifest_doc.get("registration_url"),
    }
    return _finish(contract=contract, checks=checks, metrics=metrics, record_count=len(rows), schema=schema)


def verify_window_metrics(
    table: Any,
    schema_path: Path,
    context: dict[str, Any],
) -> dict[str, Any]:
    """Verify the published streaming product against AC04 and its contract."""
    rows = table.to_pylist()
    contract = validate_rows(rows, schema_path, limit=None)
    schema = _arrow_schema(table)
    checks: dict[str, Any] = {}
    expected_count = context.get("expected_count", EXPECTED_COUNTS["traffic_window_metrics_v1"])

    required_non_null = [
        "road_id", "window_start_utc", "window_end_utc", "event_count",
        "traffic_count_total", "late_data_policy", "source_label", "watermark_ms",
        "engine_status", "product_version", "delivery_guarantee",
        "materialized_at_utc",
    ]
    null_counts: Counter[str] = Counter()
    keys: set[tuple[str, str]] = set()
    duplicates = 0
    starts: list[datetime] = []
    ends: list[datetime] = []
    non_five_minute = 0
    misaligned = 0
    min_event_count: int | None = None
    max_event_count: int | None = None
    sum_event_count = 0
    sum_traffic_count = 0
    negative_traffic_rows = 0
    late_non_null = 0
    roads: set[str] = set()
    policies: set[str] = set()
    source_labels: set[str] = set()
    engine_statuses: set[str] = set()
    delivery_guarantees: set[str] = set()
    versions: set[str] = set()
    materialized_values: list[str] = []
    watermark_values: list[int] = []

    for row in rows:
        for field in required_non_null:
            if row.get(field) is None:
                null_counts[field] += 1
        start = parse_utc(row["window_start_utc"])
        end = parse_utc(row["window_end_utc"])
        starts.append(start)
        ends.append(end)
        if start.second or start.microsecond or start.minute % 5:
            misaligned += 1
        if end - start != timedelta(minutes=5):
            non_five_minute += 1
        key = (str(row["road_id"]), iso_utc(start))
        if key in keys:
            duplicates += 1
        keys.add(key)
        event_count = int(row["event_count"])
        traffic_total = int(row["traffic_count_total"])
        sum_event_count += event_count
        sum_traffic_count += traffic_total
        min_event_count = event_count if min_event_count is None else min(min_event_count, event_count)
        max_event_count = event_count if max_event_count is None else max(max_event_count, event_count)
        if traffic_total < 0:
            negative_traffic_rows += 1
        if row.get("late_event_count") is not None:
            late_non_null += 1
        roads.add(str(row["road_id"]))
        policies.add(str(row["late_data_policy"]))
        source_labels.add(str(row["source_label"]))
        engine_statuses.add(str(row["engine_status"]))
        delivery_guarantees.add(str(row["delivery_guarantee"]))
        versions.add(str(row["product_version"]))
        materialized_values.append(iso_utc(row["materialized_at_utc"], timespec="microseconds"))
        watermark_values.append(int(row["watermark_ms"]))

    start_texts = {iso_utc(value) for value in starts}
    min_start = iso_utc(min(starts)) if starts else None
    max_start = iso_utc(max(starts)) if starts else None
    summary = context.get("ac04_summary") or {}
    window_summary = summary.get("window_metrics") or {}
    outcome = summary.get("outcome_accounting") or {}
    expected_open_tail_present = EXPECTED_OPEN_TAIL_WINDOW not in start_texts

    _check(checks, "record_count", len(rows) == expected_count, len(rows), expected_count)
    _check(checks, "business_key_unique_road_id_window_start_utc", duplicates == 0 and len(keys) == len(rows), {"duplicates": duplicates, "unique_keys": len(keys)})
    _check(checks, "required_fields_non_null", sum(null_counts.values()) == 0, dict(null_counts))
    _check(checks, "road_id_i94_wb_only", roads == {EXPECTED_STREAMING_ROAD}, sorted(roads), [EXPECTED_STREAMING_ROAD])
    _check(checks, "windows_are_aligned_five_minute_event_time", misaligned == 0 and non_five_minute == 0, {"misaligned_starts": misaligned, "non_five_minute_windows": non_five_minute})
    _check(checks, "window_end_equals_start_plus_five_minutes", non_five_minute == 0, {"non_five_minute_windows": non_five_minute}, 0)
    _check(checks, "sum_event_count_is_13000", sum_event_count == EXPECTED_WINDOW_SUM_EVENT_COUNT, sum_event_count, EXPECTED_WINDOW_SUM_EVENT_COUNT)
    _check(checks, "sum_traffic_count_total_is_42529890", sum_traffic_count == EXPECTED_WINDOW_SUM_TRAFFIC_COUNT, sum_traffic_count, EXPECTED_WINDOW_SUM_TRAFFIC_COUNT)
    _check(checks, "event_count_minimum_one", min_event_count is not None and min_event_count >= 1, {"min": min_event_count, "max": max_event_count})
    _check(checks, "traffic_count_total_non_negative", negative_traffic_rows == 0, {"negative_rows": negative_traffic_rows})
    _check(checks, "late_event_count_all_null_by_contract", late_non_null == 0, {"non_null_rows": late_non_null}, 0)
    _check(checks, "late_data_policy_present", all(bool(item) for item in policies) and len(policies) == 1, sorted(policies))
    _check(checks, "source_label_historical_source_replay", source_labels == {"historical_source_replay"}, sorted(source_labels), ["historical_source_replay"])
    _check(checks, "engine_status_live_flink", engine_statuses == {"live_flink"}, sorted(engine_statuses), ["live_flink"])
    _check(checks, "delivery_guarantee_at_least_once_kafka_sink", delivery_guarantees == {"at_least_once_kafka_sink"}, sorted(delivery_guarantees), ["at_least_once_kafka_sink"])
    _check(checks, "product_version_1_0_0", versions == {"1.0.0"}, sorted(versions), ["1.0.0"])
    _check(checks, "window_start_range_matches_ac04", (min_start, max_start) == EXPECTED_WINDOW_RANGE, {"min": min_start, "max": max_start}, list(EXPECTED_WINDOW_RANGE))
    _check(checks, "open_tail_event_not_materialized", expected_open_tail_present and max_start == EXPECTED_WINDOW_RANGE[1], {"open_tail_window": EXPECTED_OPEN_TAIL_WINDOW, "present_in_product": not expected_open_tail_present, "max_materialized_start": max_start})
    _check(checks, "materialized_at_utc_present", all(bool(item) for item in materialized_values), {"rows": len(materialized_values), "min": min(materialized_values) if materialized_values else None, "max": max(materialized_values) if materialized_values else None})
    _check(checks, "watermark_ms_integer_values_present", len(watermark_values) == len(rows) and all(isinstance(item, int) for item in watermark_values), {"count": len(watermark_values), "min": min(watermark_values) if watermark_values else None, "max": max(watermark_values) if watermark_values else None})

    _check(checks, "lineage_matches_ac04_streaming_summary", summary.get("status") == "verified" and window_summary.get("distinct_window_rows") == len(rows) and window_summary.get("sum_event_count_in_window_rows") == sum_event_count and window_summary.get("sum_traffic_count_total") == sum_traffic_count, {"ac04_status": summary.get("status"), "ac04_distinct_window_rows": window_summary.get("distinct_window_rows"), "ac04_sum_event_count": window_summary.get("sum_event_count_in_window_rows"), "ac04_sum_traffic_count_total": window_summary.get("sum_traffic_count_total")})
    _check(checks, "outcome_accounting_excludes_one_open_tail_event", outcome.get("accepted_buffered_in_open_windows_at_end") == 1 and outcome.get("accepted_contributing_to_emitted_windows") == len(rows) and outcome.get("reconciliation", {}).get("balanced") is True, {"buffered_open_tail": outcome.get("accepted_buffered_in_open_windows_at_end"), "contributing": outcome.get("accepted_contributing_to_emitted_windows"), "reconciliation_balanced": outcome.get("reconciliation", {}).get("balanced")})

    expected_staging_sha = context.get("expected_staging_sha256")
    staging_pre = context.get("staging_sha256_pre")
    staging_post = context.get("staging_sha256_post")
    published_file_sha = context.get("published_file_sha256")
    _check(checks, "published_bytes_equal_verified_staging_source", expected_staging_sha is not None and published_file_sha == expected_staging_sha, {"published_file_sha256": published_file_sha, "expected_staging_sha256": expected_staging_sha})
    _check(checks, "staging_source_preserved_before_and_after_publication", staging_pre == expected_staging_sha and staging_post == expected_staging_sha, {"staging_sha256_pre": staging_pre, "staging_sha256_post": staging_post, "expected": expected_staging_sha})

    metrics = {
        "row_count": len(rows),
        "distinct_business_keys": len(keys),
        "sum_event_count": sum_event_count,
        "sum_traffic_count_total": sum_traffic_count,
        "min_event_count": min_event_count,
        "max_event_count": max_event_count,
        "window_start_min_utc": min_start,
        "window_start_max_utc": max_start,
        "road_ids": sorted(roads),
        "late_event_count_non_null_rows": late_non_null,
        "delivery_guarantee": sorted(delivery_guarantees)[0] if len(delivery_guarantees) == 1 else sorted(delivery_guarantees),
        "open_tail_window": EXPECTED_OPEN_TAIL_WINDOW,
        "open_tail_materialized": not expected_open_tail_present,
        "materialized_at_utc_max": max(materialized_values) if materialized_values else None,
    }
    return _finish(contract=contract, checks=checks, metrics=metrics, record_count=len(rows), schema=schema)
