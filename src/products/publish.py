#!/usr/bin/env python3
"""Publish, catalogue, and independently read back the four T07 products.

The four mandatory official T07 products are:

1. ``traffic_hourly_v1`` - existing Spark Gold output under
   ``/gold/products/traffic_hourly_v1``; data files are preserved untouched.
2. ``traffic_features_v1`` - existing Spark Gold output under
   ``/gold/products/traffic_features_v1``; data files are preserved untouched.
3. ``road_image_manifest_v1`` - typed Parquet built with PyArrow from the
   genuinely acquired KITTI label metadata (metadata-only manifest; image
   pixels are not downloaded) and published under
   ``/gold/products/road_image_manifest_v1``.
4. ``traffic_window_metrics_v1`` - copied byte-for-byte from the verified T04
   streaming staging file to ``/gold/products/traffic_window_metrics_v1``; the
   staging source is preserved and streaming is not rerun.

``tlc_daily_zone_v1`` is catalogued separately as an additional analytical
dataset and never listed as an official T07 product.

Publication is idempotent: an identical existing HDFS product is left
unchanged, a differing existing product is refused unless
``--replace-existing`` is passed, and replacement archives the old HDFS
product under ``/gold/products/_archive/`` first. Every run performs a fresh
independent PyArrow read-back from HDFS and writes evidence under
``evidence/AC07/``.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from src.common.config import PROJECT_ROOT, load_config
from src.common.logging_utils import configure_logging, get_logger
from src.common.manifest import atomic_write_json, sha256_file, utc_now
from src.products.hdfs_store import HdfsStore
from src.products.validate import load_schema
from src.products.verify import (
    EXPECTED_WINDOW_RANGE,
    EXPECTED_WINDOW_SUM_EVENT_COUNT,
    EXPECTED_WINDOW_SUM_TRAFFIC_COUNT,
    verify_features,
    verify_hourly,
    verify_road_manifest,
    verify_window_metrics,
)

LOGGER = get_logger(__name__)
PRODUCT_VERSION = "1.0.0"
STUDENT_ID = "231091015"
PRODUCT_ORDER = [
    "traffic_hourly_v1",
    "traffic_features_v1",
    "road_image_manifest_v1",
    "traffic_window_metrics_v1",
]
HDFS_PRODUCTS_ROOT = "/gold/products"
HDFS_CATALOG_ROOT = "/gold/products/_catalog"
HDFS_ARCHIVE_ROOT = "/gold/products/_archive"
HDFS_URI_PREFIX = "hdfs://namenode:9000"
HDFS_STAGING_METRICS = (
    "/gold/staging/streaming/traffic_window_metrics_v1/traffic_window_metrics_v1.parquet"
)
EXPECTED_STAGING_SHA256 = "b94a30c8b280b5e2031f88a37b44d4a761d89470e6c85fe7f2aa5810994594bb"
EXPECTED_PRODUCT_FILES = {
    "traffic_hourly_v1": "direction=westbound/part-00000-51cd3343-a212-4134-9149-a2aa64530ff2.c000.snappy.parquet",
    "traffic_features_v1": "temporal_split=train/part-00000-2a208444-4f2b-4427-9275-211ee6bd3583.c000.snappy.parquet",
}

KITTI_ARROW_SCHEMA = pa.schema(
    [
        pa.field("image_id", pa.string()),
        pa.field("image_path_relative", pa.string()),
        pa.field("label_path_relative", pa.string()),
        pa.field("file_size_bytes", pa.int64()),
        pa.field("image_format", pa.string()),
        pa.field("origin", pa.string()),
        pa.field("license_note", pa.string()),
        pa.field("split", pa.string()),
        pa.field("image_available", pa.bool_()),
        pa.field("label_available", pa.bool_()),
        pa.field("sha256", pa.string()),
        pa.field("label_sha256", pa.string()),
        pa.field("object_count", pa.int64()),
        pa.field("object_classes", pa.string()),
        pa.field("product_version", pa.string()),
    ]
)


class PublicationConflictError(RuntimeError):
    """Raised when an existing product differs and replacement was not allowed."""


def _parse_csv_bool(value: str) -> bool:
    return value.strip().lower() in {"true", "1", "yes"}


def _parse_optional_str(value: str) -> str | None:
    return value if value != "" else None


def _parse_optional_int(value: str) -> int | None:
    return int(value) if value != "" else None


def publish_image_manifest(source_csv: Path, destination: Path) -> dict[str, Any]:
    """Convert the metadata-only KITTI CSV into a typed Parquet product.

    Raises:
        FileNotFoundError: If the source CSV has not been generated yet.
        ValueError: If required columns are missing.
    """
    if not source_csv.is_file():
        raise FileNotFoundError(
            f"KITTI source CSV is missing: {source_csv}. Run ingestion first."
        )
    required = {
        "image_id", "image_path_relative", "label_path_relative", "file_size_bytes",
        "image_format", "origin", "license_note", "split", "image_available",
        "label_available", "sha256", "label_sha256", "object_count",
        "object_classes", "product_version",
    }
    with source_csv.open("r", encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        columns = set(reader.fieldnames or [])
        missing = sorted(required - columns)
        if missing:
            raise ValueError(f"KITTI manifest is missing columns: {missing}")
        rows = []
        for raw in reader:
            rows.append(
                {
                    "image_id": raw["image_id"].zfill(6),
                    "image_path_relative": raw["image_path_relative"],
                    "label_path_relative": raw["label_path_relative"],
                    "file_size_bytes": _parse_optional_int(raw["file_size_bytes"]),
                    "image_format": _parse_optional_str(raw["image_format"]),
                    "origin": raw["origin"],
                    "license_note": raw["license_note"],
                    "split": raw["split"],
                    "image_available": _parse_csv_bool(raw["image_available"]),
                    "label_available": _parse_csv_bool(raw["label_available"]),
                    "sha256": _parse_optional_str(raw["sha256"]),
                    "label_sha256": _parse_optional_str(raw["label_sha256"]),
                    "object_count": int(raw["object_count"]),
                    "object_classes": raw["object_classes"],
                    "product_version": raw["product_version"],
                }
            )
    rows.sort(key=lambda item: item["image_id"])
    arrays = {
        field.name: pa.array([row[field.name] for row in rows], type=field.type)
        for field in KITTI_ARROW_SCHEMA
    }
    table = pa.Table.from_pydict(arrays, schema=KITTI_ARROW_SCHEMA)
    destination.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, destination, compression="snappy")
    return {
        "rows": table.num_rows,
        "columns": table.column_names,
        "bytes": destination.stat().st_size,
        "sha256": sha256_file(destination),
        "image_available_values": sorted(set(row["image_available"] for row in rows)),
        "label_available_values": sorted(set(row["label_available"] for row in rows)),
    }


def files_fingerprint(files: list[dict[str, Any]]) -> str:
    """Canonical dataset digest over sorted ``[relative_path, file_sha256]`` pairs."""
    ordered = sorted(files, key=lambda item: item["relative_path"])
    return hashlib.sha256(
        json.dumps(
            [[item["relative_path"], item["sha256"]] for item in ordered],
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()


def local_manifest(local_dir: Path) -> dict[str, Any]:
    """Return file sizes, SHA-256 digests and a canonical content digest."""
    local_dir = Path(local_dir)
    files: list[dict[str, Any]] = []
    for path in sorted(p for p in local_dir.rglob("*") if p.is_file()):
        files.append(
            {
                "relative_path": path.relative_to(local_dir).as_posix(),
                "size_bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )
    return {
        "file_count": len(files),
        "total_bytes": sum(item["size_bytes"] for item in files),
        "files": files,
        "content_sha256": files_fingerprint(files),
    }


def decide_publication(
    existing_manifest: dict[str, Any] | None,
    incoming_manifest: dict[str, Any],
    replace_existing: bool = False,
) -> str:
    """Choose a safe publication action without silently overwriting data."""
    if existing_manifest is None:
        return "publish_new"
    if (
        existing_manifest.get("files") == incoming_manifest.get("files")
        and existing_manifest.get("content_sha256") == incoming_manifest.get("content_sha256")
    ):
        return "unchanged_existing_identical"
    if replace_existing:
        return "archive_existing_and_replace"
    raise PublicationConflictError(
        "Existing HDFS product differs from the incoming artifact. "
        "Refusing to overwrite without --replace-existing (which archives the old product first)."
    )


def sha256_path(path: Path) -> str:
    """Hash a file, or the sorted contents of a Spark output directory."""
    if path.is_file():
        return sha256_file(path)
    digest = hashlib.sha256()
    for item in sorted(p for p in path.rglob("*") if p.is_file()):
        digest.update(item.relative_to(path).as_posix().encode("utf-8"))
        digest.update(item.read_bytes())
    return digest.hexdigest()


def read_all_parquet(path: Path) -> list[dict[str, Any]]:
    """Read every row of a bounded local Parquet file/dataset."""
    return read_product_table(path).to_pylist()


def read_product_table(path: Path) -> pa.Table:
    """Read a single Parquet file or a Spark-style partitioned output directory."""
    if path.is_file():
        return pq.read_table(path)
    parquet_parts = sorted(p for p in path.rglob("*.parquet") if p.is_file())
    if not parquet_parts:
        raise FileNotFoundError(f"No Parquet files under {path}")
    if len(parquet_parts) == 1 and not any(p.is_dir() for p in path.iterdir()):
        return pq.read_table(parquet_parts[0])
    return pq.read_table(path)


def project_relative(path: Path) -> str:
    """Return a project-relative path when possible, otherwise a POSIX path."""
    try:
        return path.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def write_text_utf8(path: Path, text: str) -> None:
    """Write a UTF-8 text file without BOM and with LF newlines."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def append_log_line(path: Path, document: dict[str, Any]) -> None:
    """Append one JSON line to a publication log."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(document, sort_keys=True, ensure_ascii=False) + "\n")


def _download_and_manifest(store: HdfsStore, hdfs_dir: str, local_dir: Path) -> dict[str, Any]:
    store.download_dir(hdfs_dir, local_dir)
    return local_manifest(local_dir)


def publish_new_or_identical(
    *,
    store: HdfsStore,
    name: str,
    local_dir: Path,
    hdfs_dest: str,
    existing_products_root: Path | None,
    replace_existing: bool,
    run_id: str,
    events_path: Path,
) -> dict[str, Any]:
    """Publish a new product directory idempotently with safe replacement."""
    incoming = local_manifest(local_dir)
    existing_manifest: dict[str, Any] | None = None
    existing_local = (
        existing_products_root / name if existing_products_root is not None else None
    )
    if existing_local is not None and existing_local.is_dir():
        existing_manifest = local_manifest(existing_local)
    elif existing_products_root is None and store.exists(hdfs_dest):
        existing_manifest = _download_and_manifest(
            store, hdfs_dest, Path(tempfile.mkdtemp(prefix="sctp_ac07_existing_"))
        )
    decision = decide_publication(existing_manifest, incoming, replace_existing=replace_existing)
    archive_path: str | None = None
    if decision == "unchanged_existing_identical":
        event = {
            "timestamp_utc": utc_now(), "run_id": run_id, "event": "product_publication",
            "product": name, "action": decision, "hdfs_path": hdfs_dest,
            "incoming_content_sha256": incoming["content_sha256"],
            "existing_content_sha256": existing_manifest["content_sha256"] if existing_manifest else None,
            "message": "Existing HDFS product is byte-identical; left untouched (no overwrite).",
        }
    else:
        if decision == "archive_existing_and_replace":
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            archive_path = f"{HDFS_ARCHIVE_ROOT}/{name}/{stamp}_{uuid.uuid4().hex[:8]}"
            store.move(hdfs_dest, archive_path)
        store.upload_directory_atomic(local_dir, hdfs_dest)
        event = {
            "timestamp_utc": utc_now(), "run_id": run_id, "event": "product_publication",
            "product": name, "action": decision, "hdfs_path": hdfs_dest,
            "archive_path": archive_path, "incoming_content_sha256": incoming["content_sha256"],
            "message": "Staged directory uploaded and atomically renamed into place; verified by fresh end-of-run read-back.",
        }
    append_log_line(events_path, event)
    LOGGER.info("product publication", extra={"extra_fields": event})
    return {"action": decision, "archive_path": archive_path, "staged": incoming}


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _schema_fields(contract: dict[str, Any], arrow_schema: list[dict[str, Any]]) -> list[dict[str, Any]]:
    properties = contract.get("properties") or {}
    required = set(contract.get("required") or [])
    fields: list[dict[str, Any]] = []
    for column in arrow_schema:
        prop = properties.get(column["name"], {})
        contract_type = prop.get("type")
        nullable = contract_type == "null" or (
            isinstance(contract_type, list) and "null" in contract_type
        )
        constraints = {
            key: prop[key]
            for key in ("enum", "const", "minimum", "maximum", "pattern", "minLength", "format")
            if key in prop
        }
        fields.append(
            {
                "name": column["name"],
                "contract_type": contract_type,
                "parquet_type": column["parquet_type"],
                "required_by_contract": column["name"] in required,
                "nullable_in_contract": nullable,
                "parquet_field_nullable": column["nullable"],
                "constraints": constraints,
            }
        )
    return fields


def _grain_and_key(name: str) -> tuple[str, list[str], dict[str, str]]:
    if name == "traffic_hourly_v1":
        return (
            "one row per road_id and UTC hour (direction partition westbound)",
            ["road_id", "window_start_utc"],
            {
                "traffic_volume_total": "vehicles per hour (sum of accepted UCI observations in that hour)",
                "observation_count": "count of accepted UCI observations contributing to the hour",
                "average_speed_kmh": "km/h (null in every row; source has no speed)",
                "window_start_utc": "UTC hour start",
            },
        )
    if name == "traffic_features_v1":
        return (
            "one row per road_id and UTC hour (feature row; temporal_split partition train/test)",
            ["road_id", "window_start_utc"],
            {
                "traffic_volume_target": "vehicles per hour (observed volume during the indexed UTC hour)",
                "lag_1_hour_volume": "vehicles per hour (immediately preceding UTC hour; null when absent)",
                "window_start_utc": "UTC hour start",
                "hour_of_day_utc": "UTC hour 0-23",
                "day_of_week_utc": "ISO day of week 1=Monday..7=Sunday",
                "month_utc": "UTC month 1-12",
                "is_weekend_utc": "boolean; true for Saturday/Sunday in UTC",
            },
        )
    if name == "road_image_manifest_v1":
        return (
            "one row per KITTI training image id (metadata-only manifest; no image pixels)",
            ["image_id"],
            {
                "image_id": "six-digit zero-padded KITTI training image id",
                "file_size_bytes": "bytes (null because image bytes are unavailable)",
                "object_count": "count of labelled objects parsed from the label file",
                "image_path_relative": "expected image path relative to a licensed KITTI root (image not present here)",
                "label_path_relative": "label path relative to the KITTI label directory",
            },
        )
    return (
        "one row per road_id and five-minute event-time window",
        ["road_id", "window_start_utc"],
        {
            "event_count": "count of unique contributing events in the five-minute window",
            "traffic_count_total": "sum of traffic_count observations in the window",
            "window_start_utc": "UTC event-time window start (inclusive)",
            "window_end_utc": "UTC event-time window end (exclusive; start + 5 minutes)",
            "watermark_ms": "event-time watermark in epoch milliseconds",
            "late_event_count": "events (null by contract; late events go to traffic.events.late)",
            "materialized_at_utc": "UTC materialization timestamp",
        },
    )


def _engine(name: str) -> str:
    return {
        "traffic_hourly_v1": "PySpark batch (Spark 4.3.0)",
        "traffic_features_v1": "PySpark batch (Spark 4.3.0)",
        "road_image_manifest_v1": "PyArrow (host-side publication from acquired KITTI label metadata)",
        "traffic_window_metrics_v1": "PyFlink 1.20.5 + Kafka (T04 materialization, published byte-for-byte)",
    }[name]


def _limitations(name: str) -> list[str]:
    return {
        "traffic_hourly_v1": [
            "Covers one westbound I-94 segment (I94-WB) in Minnesota; not a city-wide road network.",
            "average_speed_kmh is null for every row because the UCI source does not publish speed.",
            "Local source timestamps are interpreted as fixed UTC-06:00 (CST) without daylight-saving adjustment; this interpretation is recorded in source_timezone.",
            "Traffic volume is not joined to weather in this product; the UCI road and Open-Meteo grid point are different observation semantics.",
        ],
        "traffic_features_v1": [
            "Inherits all traffic_hourly_v1 limitations (single I-94 westbound road, no speed, fixed UTC-06:00 interpretation).",
            "traffic_volume_target is the observed volume during the indexed hour; it is a label, not a feature available at prediction time.",
            "lag_1_hour_volume is only the immediately preceding hour or null when that hour is absent; no future value or full-dataset statistic is used.",
            "Temporal split is chronological approximate 80/20 with the recorded UTC cutoff, never random; it is not a cross-road or cross-city generalisation benchmark.",
            "No weather features, longer lags, or rolling windows are included.",
        ],
        "road_image_manifest_v1": [
            "Metadata-only manifest: KITTI image pixels are not downloaded, stored, or redistributed; image_available=false and file_size_bytes/sha256 are null for all 7,481 rows.",
            "KITTI image download requires registration and a roughly 12 GB image archive; this project acquired only the official object-detection training label archive (7,481 label files).",
            "image_path_relative records the expected relative path when licensed image files are supplied; it does not assert that image_2/000000.png exists in this project.",
            "KITTI contains Karlsruhe driving-scene imagery metadata and is unrelated to the I-94 traffic sensor; it must not be joined as traffic counts.",
            "The KITTI development kit is not acquired (devkit_available=false).",
        ],
        "traffic_window_metrics_v1": [
            "Derived from historical replay of 13,000 genuine contributing UCI-derived Silver events (12,000 initial + 1,000 backfill) plus 1 injected valid event; it is not live traffic.",
            "Kafka sink guarantee is at-least-once (delivery_guarantee=at_least_once_kafka_sink), never exactly-once; the materialized product has one row per (road_id, window_start_utc) with 0 duplicate emissions collapsed in the final run.",
            "Expired late events are routed to traffic.events.late and are not counted back; late_event_count is null by contract.",
            "One accepted open-tail event at 2014-06-08T04:00:00Z remains buffered in Flink window state and is intentionally excluded from the 13,000 materialized rows.",
            "Covers only I94-WB and five-minute event-time windows; empty windows are absent rather than filled with zeroes.",
        ],
    }[name]


def _consumer_instructions(name: str, hdfs_path: str) -> dict[str, Any]:
    return {
        "format": "Apache Parquet (Snappy), nested partition directories under the HDFS product path for batch products",
        "hdfs_path": hdfs_path,
        "hdfs_uri": HDFS_URI_PREFIX + hdfs_path,
        "pyarrow_example": (
            f"import pyarrow.parquet as pq; table = pq.read_table('{HDFS_URI_PREFIX}{hdfs_path}') "
            "# with Hadoop filesystem support, or read a local downloaded copy"
        ),
        "local_download_example": (
            f"docker exec sctp-student-namenode-1 hdfs dfs -get {hdfs_path} /tmp/{name} "
            f"&& docker cp sctp-student-namenode-1:/tmp/{name} ./{name} "
            f"&& python -c \"import pyarrow.parquet as pq; print(pq.read_table('./{name}').schema)\""
        ),
        "consumer_notes": [
            f"Product version: {PRODUCT_VERSION}; contract: contracts/{name}.schema.json.",
            "Read all Parquet part files as one dataset; do not rely on row order.",
            "Validate against the contract and use the recorded business key for deduplication/joins.",
        ] + {
            "traffic_hourly_v1": [
                "window_start_utc is the UTC hour start; traffic_unit is vehicles_per_hour.",
                "average_speed_kmh is always null and must not be treated as zero speed.",
            ],
            "traffic_features_v1": [
                "Use temporal_split (train/test) and the recorded temporal_split_note cutoff for chronological evaluation.",
                "Traffic_volume_target is the label; lag_1_hour_available indicates whether lag_1_hour_volume is usable.",
            ],
            "road_image_manifest_v1": [
                "Manifest is metadata-only; join licensed KITTI image_2 files by image_id/image_path_relative only after supplying a licensed copy.",
                "Filter image_available=true before expecting pixel files; every row here has image_available=false.",
            ],
            "traffic_window_metrics_v1": [
                "Treat delivery_guarantee as at-least-once; use (road_id, window_start_utc) as the unique key.",
                "late_event_count is null by contract; the one open-tail event is not in this product.",
            ],
        }[name],
    }


def _provenance(
    name: str,
    context: dict[str, Any],
    verification: dict[str, Any],
) -> dict[str, Any]:
    summary = context["spark_summary"]
    outputs = summary.get("outputs") or {}
    if name in {"traffic_hourly_v1", "traffic_features_v1"}:
        data = {
            "source_id": "uci_metro_traffic",
            "source_name": "UCI Metro Interstate Traffic Volume",
            "source_license": "CC BY 4.0",
            "official_source_page": "https://archive.ics.uci.edu/dataset/492/metro+interstate+traffic+volume",
            "producer_job": summary.get("job"),
            "spark_application_id": summary.get("app_id"),
            "spark_version": summary.get("spark_version"),
            "batch_summary_file": "outputs/reports/spark_batch_summary.json",
            "lineage_file": "outputs/reports/lineage.json",
            "upstream_silver_path": outputs.get("uci_silver"),
            "source_rows_accepted": (summary.get("uci") or {}).get("accepted_rows"),
        }
        if name == "traffic_hourly_v1":
            data["upstream_edge"] = "uci_traffic_clean -> traffic_hourly_v1"
            data["transformation"] = "Group accepted UCI observations by road and UTC hour; sum hourly traffic volume and observation_count."
        else:
            data["upstream_product"] = f"{HDFS_URI_PREFIX}/gold/products/traffic_hourly_v1"
            data["upstream_edge"] = "traffic_hourly_v1 -> traffic_features_v1"
            data["transformation"] = "Derive UTC calendar features, previous-hour lag from the hourly product (null when absent), and a chronological approximate 80/20 split."
        return data
    if name == "road_image_manifest_v1":
        manifest_doc = context["kitti_manifest_json"]
        coverage = manifest_doc.get("coverage") or {}
        metrics = verification["metrics"]
        return {
            "source_id": "kitti_object_detection",
            "source_name": "KITTI Object Detection benchmark - training labels only",
            "source_license": manifest_doc.get("license"),
            "official_source_page": manifest_doc.get("official_page"),
            "registration_url": manifest_doc.get("registration_url"),
            "labels_archive_download_url": manifest_doc.get("archive_download_url"),
            "acquisition_status": manifest_doc.get("acquisition_status"),
            "image_availability": manifest_doc.get("image_availability"),
            "label_availability": manifest_doc.get("label_availability"),
            "expected_images": coverage.get("expected_images"),
            "images_downloaded": coverage.get("images_downloaded"),
            "label_files_acquired": coverage.get("label_files_acquired"),
            "source_csv": "data/raw/kitti/road_image_manifest_source.csv",
            "source_csv_sha256": metrics.get("source_csv_sha256"),
            "label_archive": "data/raw/kitti/data_object_label_2.zip",
            "label_archive_sha256": metrics.get("label_archive_sha256"),
            "label_directory": "data/raw/kitti/label_2",
            "ingestion_manifest": "data/manifests/kitti_object_detection.manifest.json",
            "retrieved_at_utc": manifest_doc.get("retrieved_at_utc"),
            "transformation": "Typed Parquet conversion of acquired KITTI label metadata CSV; label file paths, object counts, classes, and SHA-256 digests verified independently against data/raw/kitti/label_2.",
            "manifest_only": True,
        }
    ac04 = context["ac04_summary"]
    flink = ac04.get("flink") or {}
    producer = ac04.get("producer") or {}
    outcome = ac04.get("outcome_accounting") or {}
    return {
        "source_id": "uci_metro_traffic",
        "source_name": "UCI Metro Interstate Traffic Volume via Silver replay",
        "source_license": "CC BY 4.0",
        "source_label": "historical_source_replay",
        "streaming_engine": flink.get("engine"),
        "streaming_engine_status": "live_flink",
        "delivery_guarantee": "at_least_once_kafka_sink",
        "delivery_guarantee_statement": "at-least-once Kafka sink; not exactly-once",
        "upstream_silver_path": "/silver/uci_traffic_clean",
        "replay_topics": ac04.get("topics", {}).get("names", []),
        "source_staging_file": HDFS_STAGING_METRICS,
        "source_staging_sha256": EXPECTED_STAGING_SHA256,
        "ac04_summary_file": "evidence/AC04/streaming_summary.json",
        "ac04_local_parquet": "outputs/streaming/traffic_window_metrics_v1.parquet",
        "producer_counts": {
            "initial_replay_acked": producer.get("initial_replay_acked"),
            "backfill_acked": producer.get("backfill_acked"),
            "genuine_source_events_contributing": outcome.get("genuine_source_events_contributing"),
            "injected_valid_contributing": outcome.get("injected_valid_contributing"),
            "accepted_buffered_in_open_windows_at_end": outcome.get("accepted_buffered_in_open_windows_at_end"),
        },
        "transformation": "Byte-for-byte copy of verified T04 HDFS staging Parquet to the official Gold product path; streaming was not rerun and staging was preserved.",
    }


def _lineage_for(name: str, context: dict[str, Any]) -> list[dict[str, Any]]:
    edges = context["lineage_edges"]
    if name == "traffic_hourly_v1":
        return [edge for edge in edges if edge.get("to") == "traffic_hourly_v1"]
    if name == "traffic_features_v1":
        return [edge for edge in edges if edge.get("to") == "traffic_features_v1"]
    if name == "road_image_manifest_v1":
        return [
            {
                "from": "kitti_object_detection (acquired label metadata + data/raw/kitti/label_2)",
                "operation": "typed metadata-only Parquet publication with independent label-file verification",
                "to": "road_image_manifest_v1",
            }
        ]
    return [
        {
            "from": "uci_traffic_clean -> traffic.events (Kafka historical replay)",
            "operation": "PyFlink five-minute event-time windows, at-least-once Kafka sink, dedupe/collapse, HDFS staging",
            "to": "traffic_window_metrics_v1",
        }
    ]


def build_metadata(
    *,
    name: str,
    verification: dict[str, Any],
    contract: dict[str, Any],
    context: dict[str, Any],
    published_at: str,
    run_id: str,
    publication: dict[str, Any],
) -> dict[str, Any]:
    """Build complete per-product metadata from actual read-back evidence."""
    hdfs_path = f"{HDFS_PRODUCTS_ROOT}/{name}"
    grain, business_key, units = _grain_and_key(name)
    storage_info = verification["storage"]
    parquet_files = [
        item for item in storage_info["files"] if item["relative_path"].endswith(".parquet")
    ]
    if len(parquet_files) == 1:
        sha256_value = parquet_files[0]["sha256"]
        sha_definition = "SHA-256 of the single Parquet data file bytes"
    else:
        sha256_value = storage_info["content_sha256"]
        sha_definition = (
            "SHA-256 of the canonical dataset manifest over sorted [relative_path, file_sha256] pairs"
        )
    if name in {"traffic_hourly_v1", "traffic_features_v1"}:
        created_at = context["spark_summary"].get("finished_at_utc") or context["spark_summary"].get("started_at_utc")
    elif name == "road_image_manifest_v1":
        created_at = published_at
    else:
        created_at = verification["metrics"].get("materialized_at_utc_max") or published_at
    contract_checks_passed = sum(
        1 for item in verification["checks"].values() if item.get("passed") is True
    )
    return {
        "product_name": name,
        "version": PRODUCT_VERSION,
        "official_t07_product": True,
        "status": "published_and_verified" if verification["passed"] else "published_with_failures",
        "task": "T07 / AC07",
        "student_id": STUDENT_ID,
        "layer": "gold",
        "engine": _engine(name),
        "contract": f"contracts/{name}.schema.json",
        "contract_title": contract.get("title"),
        "grain": grain,
        "business_key": business_key,
        "units": units,
        "schema": {
            "columns": _schema_fields(contract, verification["schema"]),
            "required_fields": contract.get("required", []),
            "additional_properties_allowed": contract.get("additionalProperties") is not False,
        },
        "source_provenance": _provenance(name, context, verification),
        "lineage": _lineage_for(name, context),
        "created_at_utc": created_at,
        "created_at_source": (
            "spark_batch_summary.finished_at_utc"
            if name in {"traffic_hourly_v1", "traffic_features_v1"}
            else ("T07 publication build timestamp" if name == "road_image_manifest_v1" else "max(materialized_at_utc) from materialized streaming rows")
        ),
        "published_at_utc": published_at,
        "record_count": verification["record_count"],
        "storage": {
            "hdfs_path": hdfs_path,
            "hdfs_uri": HDFS_URI_PREFIX + hdfs_path,
            "format": "Parquet",
            "compression": "snappy",
            "partitioning": {
                "traffic_hourly_v1": "direction=westbound",
                "traffic_features_v1": "temporal_split=train and temporal_split=test",
                "road_image_manifest_v1": "none (single Parquet file in product directory)",
                "traffic_window_metrics_v1": "none (single Parquet file in product directory)",
            }[name],
            "file_count": storage_info["file_count"],
            "total_bytes": storage_info["total_bytes"],
            "parquet_file_count": len(parquet_files),
            "files": storage_info["files"],
            "sha256": sha256_value,
            "sha256_definition": sha_definition,
            "dataset_content_sha256": storage_info["content_sha256"],
        },
        "quality_validation": {
            "status": "passed" if verification["passed"] else "failed",
            "contract_validation": verification["contract_validation"],
            "business_rule_checks_passed": contract_checks_passed,
            "business_rule_checks_total": len(verification["checks"]),
            "failed_checks": verification["failed_checks"],
            "independent_hdfs_readback": True,
            "readback_method": "fresh hdfs dfs -get download + PyArrow full read (no Spark/Flink rerun)",
            "observed_metrics": verification["metrics"],
        },
        "known_limitations": _limitations(name),
        "consumer_read_instructions": _consumer_instructions(name, hdfs_path),
        "publication": {
            "run_id": run_id,
            "action": publication.get("action"),
            "archive_path": publication.get("archive_path"),
            "replacement_policy": "Identical existing product is left untouched; differing existing product is refused unless --replace-existing archives it first.",
        },
    }


def render_catalogue_markdown(catalogue: dict[str, Any]) -> str:
    """Render the human-readable product catalogue from the machine catalogue."""
    lines = [
        "# Data Product Catalogue (T07 / AC07)",
        "",
        f"Generated at `{catalogue['generated_at_utc']}` from independent HDFS read-back.",
        f"Project: `{catalogue['project']}`; student ID: `{catalogue['student_id']}`.",
        "",
        "The four mandatory official T07 products are listed first. Extra analytical",
        "datasets are listed separately and are not counted as mandatory products.",
        "",
        "## Official T07 products (4/4 mandatory)",
        "",
        "| Product | Version | Engine | Grain / business key | Records | HDFS location | SHA-256 | Contract validation |",
        "|---|---|---|---|---:|---|---|---|",
    ]
    for name in PRODUCT_ORDER:
        meta = catalogue["products"][name]
        validation = meta["quality_validation"]
        lines.append(
            f"| `{name}` | `{meta['version']}` | {meta['engine']} | {meta['grain']} | "
            f"{meta['record_count']:,} | `{meta['storage']['hdfs_path']}` | "
            f"`{meta['storage']['sha256']}` | {validation['status']} "
            f"({validation['contract_validation']['rows_checked']:,} rows checked, "
            f"{validation['contract_validation']['rows_failed']} failed) |"
        )
    lines.extend(["", "## Product detail", ""])
    for name in PRODUCT_ORDER:
        meta = catalogue["products"][name]
        lines.extend(
            [
                f"### `{name}`",
                "",
                f"- Status: **{meta['status']}**; version `{meta['version']}`; contract `{meta['contract']}`.",
                f"- Layer/engine: Gold / {meta['engine']}.",
                f"- Grain: {meta['grain']}.",
                f"- Business key: `{meta['business_key']}`.",
                f"- Created at: `{meta['created_at_utc']}` ({meta['created_at_source']}); published at `{meta['published_at_utc']}`.",
                f"- Record count: **{meta['record_count']:,}**.",
                f"- Storage: `{meta['storage']['hdfs_uri']}` ({meta['storage']['format']}, Snappy, {meta['storage']['total_bytes']:,} bytes across {meta['storage']['file_count']} files).",
                f"- SHA-256: `{meta['storage']['sha256']}` ({meta['storage']['sha256_definition']}).",
                f"- Independent read-back validation: **{meta['quality_validation']['status']}**; "
                f"{meta['quality_validation']['business_rule_checks_passed']}/{meta['quality_validation']['business_rule_checks_total']} business checks passed; "
                f"contract rows checked={meta['quality_validation']['contract_validation']['rows_checked']:,}, failed={meta['quality_validation']['contract_validation']['rows_failed']}.",
                "",
                "**Units:** " + "; ".join(f"`{key}` = {value}" for key, value in meta["units"].items()) + ".",
                "",
                "**Schema:**",
                "",
                "| Field | Contract type | Parquet type | Required | Nullable |",
                "|---|---|---|---|---|",
            ]
        )
        for column in meta["schema"]["columns"]:
            lines.append(
                f"| `{column['name']}` | `{column['contract_type']}` | `{column['parquet_type']}` | "
                f"{'yes' if column['required_by_contract'] else 'no'} | "
                f"{'yes' if column['nullable_in_contract'] else 'no'} |"
            )
        lines.extend(["", "**Source provenance:**", ""])
        for key, value in meta["source_provenance"].items():
            rendered = f"`{value}`" if isinstance(value, (str, int, float, bool)) or value is None else f"`{json.dumps(value, ensure_ascii=False, sort_keys=True)}`"
            lines.append(f"- `{key}`: {rendered}")
        lines.extend(["", "**Files read back from HDFS:**", "", "| Relative path | Bytes | SHA-256 |", "|---|---:|---|"])
        for item in meta["storage"]["files"]:
            lines.append(f"| `{item['relative_path']}` | {item['size_bytes']:,} | `{item['sha256']}` |")
        lines.extend(["", "**Known limitations:**", ""])
        lines.extend(f"- {item}" for item in meta["known_limitations"])
        lines.extend(
            [
                "",
                "**Consumer read instructions:**",
                "",
                f"- Format: {meta['consumer_read_instructions']['format']}.",
                f"- HDFS URI: `{meta['consumer_read_instructions']['hdfs_uri']}`.",
                f"- PyArrow: `{meta['consumer_read_instructions']['pyarrow_example']}`.",
                f"- Local download: `{meta['consumer_read_instructions']['local_download_example']}`.",
            ]
        )
        lines.extend(f"- {note}" for note in meta["consumer_read_instructions"]["consumer_notes"])
        lines.append("")
    lines.extend(["## Additional analytical datasets (not T07 mandatory products)", ""])
    for name, extra in catalogue.get("additional_datasets", {}).items():
        lines.extend(
            [
                f"### `{name}`",
                "",
                f"- Status: `{extra.get('status')}`; official T07 product: `{extra.get('official_t07_product')}`.",
                f"- HDFS location: `{extra.get('hdfs_path')}`; rows: `{extra.get('row_count')}`; engine: {extra.get('engine')}.",
                f"- Source: {extra.get('source_provenance')}.",
                f"- Note: {extra.get('note')}",
                "",
            ]
        )
    lines.extend(
        [
            "## Validation and read-back",
            "",
            f"- `evidence/AC07/product_readback_verification.json`: all four products passed = `{catalogue['readback_verification']['all_passed']}`.",
            "- `evidence/AC07/contract_validation.json`: full-row contract validation over actual read-back rows.",
            "- `evidence/AC07/checksums.json`: every HDFS file's size and SHA-256.",
            "- `evidence/AC07/hdfs_gold_products_listing.txt`: final HDFS listing.",
            "",
            "## Safe replacement procedure",
            "",
            "1. Re-running the publisher is idempotent: an identical existing HDFS product is left untouched (`unchanged_existing_identical`).",
            "2. If an existing product differs, publication is refused by default with `PublicationConflictError`; nothing is overwritten.",
            "3. Only with an explicit `--replace-existing` flag is the old HDFS directory archived under `/gold/products/_archive/<product>/<UTC-timestamp>_<id>/`, then the staged replacement is atomically renamed into place.",
            "4. Every run re-downloads all four products from HDFS and writes fresh read-back evidence before updating the catalogue.",
            "",
        ]
    )
    return "\n".join(lines)


def render_data_products_markdown(catalogue: dict[str, Any]) -> str:
    """Render the consumer/operator guide ``docs/DATA_PRODUCTS.md``."""
    lines = [
        "# Data Products (T07 / AC07)",
        "",
        "This document is generated from the verified machine catalogue",
        "`outputs/products/product_catalog.json` (copy: `evidence/AC07/product_catalog.json`)",
        "and the independent HDFS read-back verification",
        "`evidence/AC07/product_readback_verification.json`.",
        "",
        "## Official T07 product set",
        "",
        "Exactly four mandatory Gold products are assessed for T07 / AC07:",
        "",
        "1. `traffic_hourly_v1` - Spark Gold road-hour traffic volume.",
        "2. `traffic_features_v1` - Spark Gold time-safe features and chronological split.",
        "3. `road_image_manifest_v1` - metadata-only KITTI inventory (no image pixels).",
        "4. `traffic_window_metrics_v1` - PyFlink five-minute streaming window metrics.",
        "",
        "`tlc_daily_zone_v1` is retained under `/gold/products/tlc_daily_zone_v1` as an",
        "additional analytical output from T03 and is catalogued separately below; it is",
        "never a substitute for any of the four mandatory products.",
        "",
        "## Machine-readable catalogue and contracts",
        "",
        "| Artifact | Location |",
        "|---|---|",
        "| Machine catalogue | `outputs/products/product_catalog.json`, `evidence/AC07/product_catalog.json`, HDFS `/gold/products/_catalog/product_catalog.json` |",
        "| Per-product metadata | `outputs/products/metadata/<product>.json`, `evidence/AC07/metadata/`, HDFS `/gold/products/_catalog/<product>.json` |",
        "| Contract validation | `outputs/products/contract_validation.json`, `evidence/AC07/contract_validation.json` |",
        "| Independent read-back | `evidence/AC07/product_readback_verification.json`, `evidence/AC07/reports/<product>_report.json` |",
        "| JSON contracts | `contracts/{traffic_hourly_v1,traffic_features_v1,road_image_manifest_v1,traffic_window_metrics_v1}.schema.json` |",
        "| Human catalogue | `docs/DATA_PRODUCT_CATALOGUE.md` |",
        "",
        "## Product summary",
        "",
        "| Product | Version | Records | Grain | Business key | HDFS path | SHA-256 | Validation |",
        "|---|---|---:|---|---|---|---|---|",
    ]
    for name in PRODUCT_ORDER:
        meta = catalogue["products"][name]
        lines.append(
            f"| `{name}` | `{meta['version']}` | {meta['record_count']:,} | {meta['grain']} | "
            f"`{', '.join(meta['business_key'])}` | `{meta['storage']['hdfs_path']}` | `{meta['storage']['sha256']}` | "
            f"{meta['quality_validation']['status']} |"
        )
    lines.extend(
        [
            "",
            "## How to consume a product",
            "",
            "All four products are Apache Parquet (Snappy) under HDFS `/gold/products/`.",
            "Consumers can read them with PyArrow after either:",
            "",
            "1. Reading the HDFS URI (`hdfs://namenode:9000/gold/products/<product>`) from an",
            "   environment with Hadoop filesystem support; or",
            "2. Downloading the product directory through the running NameNode container:",
            "",
            "```powershell",
            "docker exec sctp-student-namenode-1 hdfs dfs -get /gold/products/<product> /tmp/<product>",
            "docker cp sctp-student-namenode-1:/tmp/<product> ./<product>",
            ".venv/Scripts/python.exe -c \"import pyarrow.parquet as pq; t = pq.read_table('./<product>'); print(t.schema); print(t.num_rows)\"",
            "```",
            "",
            "Read all Parquet parts as one dataset; row order is not part of the contract.",
            "Validate rows against `contracts/<product>.schema.json` and use the listed",
            "business key for joins and uniqueness.",
            "",
            "## Per-product semantics and limitations",
            "",
        ]
    )
    for name in PRODUCT_ORDER:
        meta = catalogue["products"][name]
        lines.extend(
            [
                f"### `{name}`",
                "",
                f"- Status: **{meta['status']}** (contract rows checked: {meta['quality_validation']['contract_validation']['rows_checked']:,}; failed: {meta['quality_validation']['contract_validation']['rows_failed']}; business checks: {meta['quality_validation']['business_rule_checks_passed']}/{meta['quality_validation']['business_rule_checks_total']}).",
                f"- Engine: {meta['engine']}. Layer: Gold. Version: `{meta['version']}`.",
                f"- Storage: `{meta['storage']['hdfs_uri']}`; {meta['storage']['total_bytes']:,} bytes; {meta['storage']['file_count']} files; SHA-256 `{meta['storage']['sha256']}`.",
                f"- Business key: `{', '.join(meta['business_key'])}`.",
                f"- Units: " + "; ".join(f"`{key}` = {value}" for key, value in meta["units"].items()) + ".",
                f"- Source: `{meta['source_provenance'].get('source_id')}`; provenance details are in the catalogue and per-product metadata JSON.",
                "",
                "Known limitations:",
                "",
            ]
        )
        lines.extend(f"- {item}" for item in meta["known_limitations"])
        lines.extend(
            [
                "",
                "Consumer notes:",
                "",
            ]
        )
        lines.extend(f"- {note}" for note in meta["consumer_read_instructions"]["consumer_notes"])
        lines.append("")
    lines.extend(["## Additional datasets", ""])
    for name, extra in catalogue.get("additional_datasets", {}).items():
        lines.extend(
            [
                f"- `{name}`: `{extra.get('status')}`. HDFS `{extra.get('hdfs_path')}`; rows `{extra.get('row_count')}`. {extra.get('note')}",
            ]
        )
    lines.extend(
        [
            "",
            "## Publication, idempotency, and safe replacement",
            "",
            "- Publication is performed by `scripts/70_publish_products.ps1` -> `python -m src.products.publish`.",
            "- The two Spark batch products are verified in place and never rewritten by the publisher; only their metadata is formalized.",
            "- `road_image_manifest_v1` is built from the acquired KITTI label metadata CSV and published as a new product directory.",
            "- `traffic_window_metrics_v1` is published as a byte-identical copy of the verified T04 HDFS staging Parquet; the staging file remains untouched and streaming is not rerun.",
            "- Re-running with identical artifacts leaves existing HDFS product directories unchanged and records `unchanged_existing_identical`.",
            "- A differing existing product is refused by default (`PublicationConflictError`). Explicit `--replace-existing` first archives the old HDFS product under `/gold/products/_archive/<product>/<UTC-timestamp>_<id>/` before atomic rename of the replacement.",
            "- Every run performs an independent fresh HDFS download and full PyArrow read-back, writing evidence under `evidence/AC07/`.",
            "",
            "## Honest notes",
            "",
            "- `average_speed_kmh` is null for every `traffic_hourly_v1` row because UCI has no speed field.",
            "- `image_available=false`, `file_size_bytes=null`, and `sha256=null` for every `road_image_manifest_v1` row; KITTI image pixels are not downloaded or redistributed.",
            "- `late_event_count` is null by contract; the streaming delivery guarantee is at-least-once (`at_least_once_kafka_sink`), never exactly-once; the one accepted open-tail event remains outside the 13,000 materialized rows.",
            "",
        ]
    )
    return "\n".join(lines)


def _read_context(config: Any) -> dict[str, Any]:
    reports = config.path("paths.reports")
    summary = _load_json(reports / "spark_batch_summary.json")
    lineage = _load_json(reports / "lineage.json")
    ac04_summary = _load_json(PROJECT_ROOT / "evidence" / "AC04" / "streaming_summary.json")
    kitti_manifest_path = config.path("paths.manifests") / "kitti_object_detection.manifest.json"
    kitti_manifest = _load_json(kitti_manifest_path)
    return {
        "spark_summary": summary,
        "lineage_edges": lineage.get("edges") or [],
        "lineage_document": lineage,
        "ac04_summary": ac04_summary,
        "kitti_manifest_json": kitti_manifest,
        "kitti_manifest_path": kitti_manifest_path,
        "source_csv": config.path("paths.raw") / "kitti" / "road_image_manifest_source.csv",
        "label_dir": config.path("paths.raw") / "kitti" / "label_2",
        "label_archive": config.path("paths.raw") / "kitti" / "data_object_label_2.zip",
    }


def _capture_hdfs_evidence(store: HdfsStore, evidence_dir: Path) -> None:
    listing, fsck = store.capture_listing_and_fsck(HDFS_PRODUCTS_ROOT)
    header = f"# Captured at {utc_now()} via docker exec {store.container} hdfs dfs -ls -R /gold/products\n"
    write_text_utf8(evidence_dir / "hdfs_gold_products_listing.txt", header + listing)
    write_text_utf8(evidence_dir / "hdfs_gold_products_fsck.txt", fsck)


def main(argv: list[str] | None = None) -> int:
    """Publish products, verify them from HDFS, and write all T07 evidence."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--products-dir", type=Path)
    parser.add_argument("--contracts-dir", type=Path)
    parser.add_argument("--kitti-source-csv", type=Path)
    parser.add_argument("--streaming-dir", type=Path)
    parser.add_argument("--evidence-dir", type=Path)
    parser.add_argument("--replace-existing", action="store_true",
                        help="Archive a differing existing HDFS product before replacing it")
    parser.add_argument("--hdfs-container", default="sctp-student-namenode-1")
    parser.add_argument("--allow-missing", action="store_true",
                        help="Kept for CLI compatibility; publication still requires all four products")
    args = parser.parse_args(argv)

    config = load_config()
    configure_logging(log_file=config.path("paths.logs") / "publish.log")
    products_dir = args.products_dir or config.path("paths.products")
    contracts_dir = args.contracts_dir or PROJECT_ROOT / "contracts"
    streaming_dir = args.streaming_dir or config.path("paths.streaming")
    kitti_source = args.kitti_source_csv or (config.path("paths.raw") / "kitti" / "road_image_manifest_source.csv")
    evidence_dir = args.evidence_dir or (PROJECT_ROOT / "evidence" / "AC07")
    products_dir.mkdir(parents=True, exist_ok=True)
    evidence_dir.mkdir(parents=True, exist_ok=True)
    docs_dir = PROJECT_ROOT / "docs"
    events_path = evidence_dir / "publication_log.jsonl"

    run_id = f"publish-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:8]}"
    started_at = utc_now()
    append_log_line(events_path, {
        "timestamp_utc": started_at, "run_id": run_id, "event": "run_started",
        "replace_existing": args.replace_existing, "hdfs_container": args.hdfs_container,
        "products": PRODUCT_ORDER,
    })
    LOGGER.info("starting T07 product publication", extra={"extra_fields": {"run_id": run_id, "replace_existing": args.replace_existing}})

    store = HdfsStore(args.hdfs_container)
    context = _read_context(config)
    temp_base = Path(r"C:\Users\surface\AppData\Local\Temp\opencode")
    if not temp_base.is_dir():
        temp_base = Path(tempfile.gettempdir())
    temp_root = Path(tempfile.mkdtemp(prefix="sctp_ac07_", dir=temp_base))
    publication_results: dict[str, dict[str, Any]] = {}
    try:
        # 1. Pre-publication verification of the streaming staging source.
        staging_pre_bytes = store.read_file_bytes(HDFS_STAGING_METRICS)
        staging_pre_file = temp_root / "staging_pre" / "traffic_window_metrics_v1.parquet"
        staging_pre_file.parent.mkdir(parents=True, exist_ok=True)
        staging_pre_file.write_bytes(staging_pre_bytes)
        staging_pre_sha = hashlib.sha256(staging_pre_bytes).hexdigest()
        if staging_pre_sha != EXPECTED_STAGING_SHA256:
            raise RuntimeError(
                f"Streaming staging SHA-256 mismatch: {staging_pre_sha} != {EXPECTED_STAGING_SHA256}"
            )
        local_streaming = streaming_dir / "traffic_window_metrics_v1.parquet"
        local_streaming_sha = sha256_file(local_streaming) if local_streaming.is_file() else None
        if local_streaming_sha is not None and local_streaming_sha != EXPECTED_STAGING_SHA256:
            raise RuntimeError(f"Local streaming materialization hash changed: {local_streaming_sha}")

        # Snapshot the current HDFS product tree once for idempotency decisions.
        pre_products_root = temp_root / "products_pre"
        store.download_dir(HDFS_PRODUCTS_ROOT, pre_products_root)

        # 2. Build/publish metadata products and idempotently publish the two new HDFS products.
        road_parquet = products_dir / "road_image_manifest_v1.parquet"
        built_road = publish_image_manifest(kitti_source, road_parquet)
        stage_road = temp_root / "stage_road_image_manifest_v1"
        stage_road.mkdir()
        shutil.copy2(road_parquet, stage_road / "road_image_manifest_v1.parquet")
        (stage_road / "_SUCCESS").write_bytes(b"")
        publication_results["road_image_manifest_v1"] = publish_new_or_identical(
            store=store, name="road_image_manifest_v1", local_dir=stage_road,
            hdfs_dest=f"{HDFS_PRODUCTS_ROOT}/road_image_manifest_v1",
            existing_products_root=pre_products_root,
            replace_existing=args.replace_existing, run_id=run_id, events_path=events_path,
        )

        window_local = products_dir / "traffic_window_metrics_v1.parquet"
        window_local.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(staging_pre_file, window_local)
        stage_window = temp_root / "stage_traffic_window_metrics_v1"
        stage_window.mkdir()
        shutil.copy2(staging_pre_file, stage_window / "traffic_window_metrics_v1.parquet")
        (stage_window / "_SUCCESS").write_bytes(b"")
        publication_results["traffic_window_metrics_v1"] = publish_new_or_identical(
            store=store, name="traffic_window_metrics_v1", local_dir=stage_window,
            hdfs_dest=f"{HDFS_PRODUCTS_ROOT}/traffic_window_metrics_v1",
            existing_products_root=pre_products_root,
            replace_existing=args.replace_existing, run_id=run_id, events_path=events_path,
        )
        for name in ("traffic_hourly_v1", "traffic_features_v1"):
            publication_results[name] = {
                "action": "verified_existing_batch_output_preserved_untouched",
                "archive_path": None,
            }

        # 3. Fresh post-publication staging check (prove staging was preserved).
        staging_post_sha = hashlib.sha256(store.read_file_bytes(HDFS_STAGING_METRICS)).hexdigest()
        if staging_post_sha != EXPECTED_STAGING_SHA256:
            raise RuntimeError("Streaming staging source changed during publication")

        # 4. Independent read-back of all four products from one fresh HDFS snapshot.
        verification_context = {
            "spark_summary": context["spark_summary"],
            "lineage_edges": context["lineage_edges"],
            "ac04_summary": context["ac04_summary"],
            "kitti_manifest_json": context["kitti_manifest_json"],
            "kitti_manifest_path": context["kitti_manifest_path"],
            "source_csv": context["source_csv"],
            "label_dir": context["label_dir"],
            "label_archive": context["label_archive"],
            "staging_sha256_pre": staging_pre_sha,
            "staging_sha256_post": staging_post_sha,
            "expected_staging_sha256": EXPECTED_STAGING_SHA256,
        }
        readback_root = temp_root / "products_now"
        store.download_dir(HDFS_PRODUCTS_ROOT, readback_root)
        readback: dict[str, dict[str, Any]] = {}
        readback_manifests: dict[str, dict[str, Any]] = {}

        hourly_dir = readback_root / "traffic_hourly_v1"
        manifest = local_manifest(hourly_dir)
        table = read_product_table(hourly_dir)
        hourly_result, hourly_index = verify_hourly(
            table, contracts_dir / "traffic_hourly_v1.schema.json", verification_context
        )
        del table
        hourly_result["hdfs_path"] = f"{HDFS_PRODUCTS_ROOT}/traffic_hourly_v1"
        hourly_result["hdfs_uri"] = f"{HDFS_URI_PREFIX}{hourly_result['hdfs_path']}"
        hourly_result["storage"] = manifest
        readback["traffic_hourly_v1"] = hourly_result
        readback_manifests["traffic_hourly_v1"] = manifest

        features_dir = readback_root / "traffic_features_v1"
        manifest = local_manifest(features_dir)
        table = read_product_table(features_dir)
        features_result = verify_features(
            table, contracts_dir / "traffic_features_v1.schema.json", verification_context, hourly_index
        )
        del table
        features_result["hdfs_path"] = f"{HDFS_PRODUCTS_ROOT}/traffic_features_v1"
        features_result["hdfs_uri"] = f"{HDFS_URI_PREFIX}{features_result['hdfs_path']}"
        features_result["storage"] = manifest
        readback["traffic_features_v1"] = features_result
        readback_manifests["traffic_features_v1"] = manifest

        road_dir = readback_root / "road_image_manifest_v1"
        manifest = local_manifest(road_dir)
        table = read_product_table(road_dir)
        road_result = verify_road_manifest(
            table, contracts_dir / "road_image_manifest_v1.schema.json", verification_context
        )
        del table
        road_result["hdfs_path"] = f"{HDFS_PRODUCTS_ROOT}/road_image_manifest_v1"
        road_result["hdfs_uri"] = f"{HDFS_URI_PREFIX}{road_result['hdfs_path']}"
        road_result["storage"] = manifest
        readback["road_image_manifest_v1"] = road_result
        readback_manifests["road_image_manifest_v1"] = manifest

        window_dir = readback_root / "traffic_window_metrics_v1"
        manifest = local_manifest(window_dir)
        window_parquet_sha = sha256_file(window_dir / "traffic_window_metrics_v1.parquet")
        verification_context["published_file_sha256"] = window_parquet_sha
        table = read_product_table(window_dir / "traffic_window_metrics_v1.parquet")
        window_result = verify_window_metrics(
            table, contracts_dir / "traffic_window_metrics_v1.schema.json", verification_context
        )
        del table
        window_result["hdfs_path"] = f"{HDFS_PRODUCTS_ROOT}/traffic_window_metrics_v1"
        window_result["hdfs_uri"] = f"{HDFS_URI_PREFIX}{window_result['hdfs_path']}"
        window_result["storage"] = manifest
        readback["traffic_window_metrics_v1"] = window_result
        readback_manifests["traffic_window_metrics_v1"] = manifest

        # Verify the new products' HDFS read-back bytes equal the staged artifacts.
        for name in ("road_image_manifest_v1", "traffic_window_metrics_v1"):
            staged = publication_results[name].get("staged")
            if staged is not None and readback_manifests[name]["files"] != staged["files"]:
                raise RuntimeError(f"Post-publication HDFS bytes differ from staged artifact: {name}")

        # Keep small read-back snapshots as evidence so tests can inspect actual
        # published Parquet bytes offline (total is only ~2 MB).
        snapshot_root = evidence_dir / "readback_copies"
        if snapshot_root.exists():
            shutil.rmtree(snapshot_root)
        snapshot_root.mkdir(parents=True, exist_ok=True)
        for name in PRODUCT_ORDER:
            shutil.copytree(readback_root / name, snapshot_root / name)

        all_passed = all(readback[name]["passed"] for name in PRODUCT_ORDER)
        readback_doc = {
            "generated_at_utc": utc_now(),
            "task": "T07 / AC07 - independent read-back verification of four official data products",
            "student_id": STUDENT_ID,
            "method": (
                "Fresh `docker exec sctp-student-namenode-1 hdfs dfs -get /gold/products ...` snapshot "
                "into a host temporary directory, then PyArrow full read (`pq.read_table`), full-row "
                "JSON-contract validation (`limit=None`, all rows), product-specific business-rule "
                "checks, source comparison, and SHA-256 of the actual downloaded bytes. No Spark, "
                "Kafka, or Flink service was started and no producer in-memory state was trusted."
            ),
            "readback_copies": "evidence/AC07/readback_copies/",
            "hdfs_container": store.container,
            "hdfs_products_root": HDFS_PRODUCTS_ROOT,
            "products_checked": PRODUCT_ORDER,
            "all_passed": all_passed,
            "passed_count": sum(1 for name in PRODUCT_ORDER if readback[name]["passed"]),
            "products": readback,
        }

        # 5. Compare batch products and staging against the pre-publication baseline.
        baseline_path = evidence_dir / "hdfs_baseline_manifest.json"
        baseline_preservation: dict[str, Any] = {"baseline_file": project_relative(baseline_path)}
        if baseline_path.is_file():
            baseline = _load_json(baseline_path)
            for name in ("traffic_hourly_v1", "traffic_features_v1"):
                base_entry = (baseline.get("products") or {}).get(name) or {}
                base_files = base_entry.get("files")
                baseline_preservation[name] = {
                    "unchanged": base_files == readback_manifests[name]["files"],
                    "baseline_file_count": len(base_files) if base_files else None,
                    "readback_file_count": len(readback_manifests[name]["files"]),
                    "baseline_content_sha256": (
                        base_entry.get("content_sha256") or (files_fingerprint(base_files) if base_files else None)
                    ),
                    "readback_content_sha256": readback_manifests[name]["content_sha256"],
                }
            base_staging = ((baseline.get("staging") or {}).get("traffic_window_metrics_v1") or {}).get("files") or []
            baseline_preservation["traffic_window_metrics_v1_staging"] = {
                "unchanged": len(base_staging) == 1 and base_staging[0].get("sha256") == staging_post_sha,
                "baseline_sha256": base_staging[0].get("sha256") if base_staging else None,
                "pre_publication_sha256": staging_pre_sha,
                "post_publication_sha256": staging_post_sha,
            }
            # Verify the additional analytical TLC dataset was not modified either.
            tlc_dir = readback_root / "tlc_daily_zone_v1"
            if tlc_dir.is_dir():
                tlc_manifest = local_manifest(tlc_dir)
                base_tlc_files = ((baseline.get("products") or {}).get("tlc_daily_zone_v1") or {}).get("files")
                baseline_preservation["tlc_daily_zone_v1"] = {
                    "unchanged": base_tlc_files == tlc_manifest["files"],
                    "file_count": tlc_manifest["file_count"],
                }
            for name in ("traffic_hourly_v1", "traffic_features_v1"):
                if not baseline_preservation[name]["unchanged"]:
                    readback_doc["all_passed"] = False
                    raise RuntimeError(f"Verified batch product changed unexpectedly: {name}")
            if not baseline_preservation["traffic_window_metrics_v1_staging"]["unchanged"]:
                raise RuntimeError("Streaming staging baseline hash changed")
            if "tlc_daily_zone_v1" in baseline_preservation and not baseline_preservation["tlc_daily_zone_v1"]["unchanged"]:
                raise RuntimeError("Additional tlc_daily_zone_v1 output changed unexpectedly")
        write_text_utf8(evidence_dir / "baseline_preservation.json", json.dumps(baseline_preservation, indent=2, sort_keys=True) + "\n")

        # 6. Build catalogue, validation, checksums, lineage, KITTI limitations and reports.
        generated_at = utc_now()
        contracts = {
            name: load_schema(contracts_dir / f"{name}.schema.json") for name in PRODUCT_ORDER
        }
        metadata: dict[str, dict[str, Any]] = {}
        for name in PRODUCT_ORDER:
            metadata[name] = build_metadata(
                name=name, verification=readback[name], contract=contracts[name], context=context,
                published_at=generated_at, run_id=run_id, publication=publication_results[name],
            )

        validation_results: dict[str, Any] = {}
        for name in PRODUCT_ORDER:
            contract_result = dict(readback[name]["contract_validation"])
            contract_result["product_name"] = name
            contract_result["business_rule_checks_passed"] = metadata[name]["quality_validation"]["business_rule_checks_passed"]
            contract_result["business_rule_checks_total"] = metadata[name]["quality_validation"]["business_rule_checks_total"]
            contract_result["readback_verified"] = readback[name]["passed"]
            validation_results[name] = contract_result
        validation_doc = {
            "generated_at_utc": generated_at,
            "products_validated": PRODUCT_ORDER,
            "all_passed": all_passed and all(result["passed"] for result in validation_results.values()),
            "results": validation_results,
        }

        checksums_doc = {
            "generated_at_utc": generated_at,
            "hash_algorithm": "SHA-256",
            "products": {
                name: {
                    "hdfs_path": metadata[name]["storage"]["hdfs_path"],
                    "sha256": metadata[name]["storage"]["sha256"],
                    "dataset_content_sha256": metadata[name]["storage"]["dataset_content_sha256"],
                    "total_bytes": metadata[name]["storage"]["total_bytes"],
                    "files": metadata[name]["storage"]["files"],
                }
                for name in PRODUCT_ORDER
            },
            "streaming_staging_source": {
                "hdfs_path": HDFS_STAGING_METRICS,
                "sha256_pre_publication": staging_pre_sha,
                "sha256_post_publication": staging_post_sha,
                "local_materialization_sha256": local_streaming_sha,
                "published_product_sha256": window_parquet_sha,
                "preserved": staging_pre_sha == staging_post_sha == EXPECTED_STAGING_SHA256,
            },
        }

        lineage_doc = {
            "generated_at_utc": generated_at,
            "source_lineage_file": "outputs/reports/lineage.json",
            "source_lineage": context["lineage_document"],
            "products": {
                name: {
                    "source_provenance": metadata[name]["source_provenance"],
                    "lineage": metadata[name]["lineage"],
                    "business_key": metadata[name]["business_key"],
                }
                for name in PRODUCT_ORDER
            },
        }

        kitti_meta = context["kitti_manifest_json"]
        road_meta = readback["road_image_manifest_v1"]["metrics"]
        kitti_limitations = {
            "generated_at_utc": generated_at,
            "product_name": "road_image_manifest_v1",
            "contract_compliant": readback["road_image_manifest_v1"]["passed"],
            "blocked": False,
            "blocked_reason": None,
            "why_not_blocked": (
                "The official final-project specification permits the road-image product to be a "
                "manifest pointing to images through licensed access, and the official contract "
                "permits image_available=false with null file_size_bytes and sha256. The product is "
                "therefore published truthfully as metadata-only, not blocked."
            ),
            "acquisition_status": kitti_meta.get("acquisition_status"),
            "image_availability": kitti_meta.get("image_availability"),
            "label_availability": kitti_meta.get("label_availability"),
            "expected_images": (kitti_meta.get("coverage") or {}).get("expected_images"),
            "images_downloaded": (kitti_meta.get("coverage") or {}).get("images_downloaded"),
            "label_files_acquired": (kitti_meta.get("coverage") or {}).get("label_files_acquired"),
            "devkit_available": kitti_meta.get("devkit_available"),
            "manifest_rows": readback["road_image_manifest_v1"]["record_count"],
            "image_available_true_rows": road_meta.get("image_available_true_rows"),
            "image_available_false_rows": road_meta.get("image_available_false_rows"),
            "label_available_true_rows": road_meta.get("label_available_true_rows"),
            "label_files_verified": road_meta.get("label_files_verified"),
            "total_objects": road_meta.get("total_objects"),
            "image_files_present": road_meta.get("image_files_present"),
            "source_csv": "data/raw/kitti/road_image_manifest_source.csv",
            "source_csv_sha256": road_meta.get("source_csv_sha256"),
            "label_archive": "data/raw/kitti/data_object_label_2.zip",
            "label_archive_sha256": road_meta.get("label_archive_sha256"),
            "label_directory": "data/raw/kitti/label_2",
            "ingestion_manifest": "data/manifests/kitti_object_detection.manifest.json",
            "official_page": kitti_meta.get("official_page"),
            "registration_url": kitti_meta.get("registration_url"),
            "archive_size_note": "The KITTI image archive is roughly 12 GB and requires registration/e-mail access; image pixels are not redistributed here.",
            "license_note": kitti_meta.get("license"),
            "manual_access_steps": kitti_meta.get("manual_access_steps"),
            "known_limitations": metadata["road_image_manifest_v1"]["known_limitations"],
        }

        tlc_summary = context["spark_summary"].get("tlc") or {}
        tlc_hdfs = f"{HDFS_PRODUCTS_ROOT}/tlc_daily_zone_v1"
        tlc_files = ((baseline_preservation.get("tlc_daily_zone_v1") or {}).get("file_count"))
        catalogue = {
            "catalogue_version": "1.0.0",
            "generated_at_utc": generated_at,
            "project": config.require("project.name"),
            "student_id": STUDENT_ID,
            "task": "T07 / AC07 - four consumable data products",
            "products": metadata,
            "additional_datasets": {
                "tlc_daily_zone_v1": {
                    "name": "tlc_daily_zone_v1",
                    "official_t07_product": False,
                    "status": "additional_analytical_dataset_preserved_not_assessed_as_t07_product",
                    "layer": "gold",
                    "engine": "PySpark batch (Spark 4.3.0)",
                    "hdfs_path": tlc_hdfs,
                    "hdfs_uri": HDFS_URI_PREFIX + tlc_hdfs,
                    "row_count": tlc_summary.get("daily_zone_rows"),
                    "observed_file_count": tlc_files,
                    "source_provenance": "nyc_tlc_trips (NYC yellow taxi trips 2024-01); T03 daily zone aggregation",
                    "note": (
                        "Extra analytical dataset from T03 and listed for inventory completeness only. "
                        "It is NYC taxi demand, unrelated to I-94 traffic sensor counts, and is never "
                        "a substitute for any of the four mandatory T07 products."
                    ),
                    "known_limitations": [
                        "NYC yellow taxi trip demand is not road-sensor vehicle counts and is not joined to I-94 traffic.",
                        "Not contract-validated as a T07 mandatory product; no official T07 schema exists for it.",
                    ],
                }
            },
            "validation": validation_doc,
            "readback_verification": {
                "file": "evidence/AC07/product_readback_verification.json",
                "generated_at_utc": readback_doc["generated_at_utc"],
                "all_passed": readback_doc["all_passed"],
                "passed_count": readback_doc["passed_count"],
                "method": readback_doc["method"],
            },
            "baseline_preservation": baseline_preservation,
            "replacement_policy": {
                "idempotent": "An identical existing HDFS product is left untouched (`unchanged_existing_identical`).",
                "default_on_difference": "Refuse with PublicationConflictError; no overwrite.",
                "documented_replacement": "With explicit --replace-existing, archive the old HDFS directory under /gold/products/_archive/<product>/<UTC-timestamp>_<id>/ then atomically rename the verified staged replacement into place.",
                "verified_batch_products": "traffic_hourly_v1 and traffic_features_v1 are verified in place and never rewritten by the publisher; only metadata is added under /gold/products/_catalog/.",
            },
            "evidence_paths": {
                "readback": "evidence/AC07/product_readback_verification.json",
                "reports": "evidence/AC07/reports/",
                "metadata": "evidence/AC07/metadata/",
                "readback_copies": "evidence/AC07/readback_copies/",
                "contract_validation": "evidence/AC07/contract_validation.json",
                "checksums": "evidence/AC07/checksums.json",
                "lineage": "evidence/AC07/lineage.json",
                "kitti_limitations": "evidence/AC07/kitti_limitations.json",
                "hdfs_listing": "evidence/AC07/hdfs_gold_products_listing.txt",
                "hdfs_fsck": "evidence/AC07/hdfs_gold_products_fsck.txt",
                "publication_log": "evidence/AC07/publication_log.jsonl",
                "baseline_snapshot": "evidence/AC07/hdfs_baseline_manifest.json",
                "schemas": "evidence/AC07/schemas/",
            },
        }

        # 7. Write local outputs, evidence copies, per-product reports and docs.
        metadata_dir = products_dir / "metadata"
        evidence_metadata_dir = evidence_dir / "metadata"
        reports_dir = evidence_dir / "reports"
        schemas_dir = evidence_dir / "schemas"
        for directory in (metadata_dir, evidence_metadata_dir, reports_dir, schemas_dir):
            directory.mkdir(parents=True, exist_ok=True)
        atomic_write_json(products_dir / "product_catalog.json", catalogue)
        atomic_write_json(products_dir / "contract_validation.json", validation_doc)
        atomic_write_json(evidence_dir / "product_catalog.json", catalogue)
        atomic_write_json(evidence_dir / "contract_validation.json", validation_doc)
        atomic_write_json(evidence_dir / "product_readback_verification.json", readback_doc)
        atomic_write_json(evidence_dir / "checksums.json", checksums_doc)
        atomic_write_json(evidence_dir / "lineage.json", lineage_doc)
        atomic_write_json(evidence_dir / "kitti_limitations.json", kitti_limitations)
        for name in PRODUCT_ORDER:
            atomic_write_json(metadata_dir / f"{name}.json", metadata[name])
            atomic_write_json(evidence_metadata_dir / f"{name}.json", metadata[name])
            shutil.copy2(contracts_dir / f"{name}.schema.json", schemas_dir / f"{name}.schema.json")
            report = {
                "generated_at_utc": generated_at,
                "product_name": name,
                "official_t07_product": True,
                "metadata": metadata[name],
                "readback_verification": readback[name],
            }
            atomic_write_json(reports_dir / f"{name}_report.json", report)
        write_text_utf8(docs_dir / "DATA_PRODUCT_CATALOGUE.md", render_catalogue_markdown(catalogue))
        write_text_utf8(docs_dir / "DATA_PRODUCTS.md", render_data_products_markdown(catalogue))

        # 8. Formal metadata catalogue is also stored in HDFS under _catalog/.
        catalog_hdfs_files = [
            products_dir / "product_catalog.json",
            products_dir / "contract_validation.json",
            evidence_dir / "product_readback_verification.json",
        ] + [metadata_dir / f"{name}.json" for name in PRODUCT_ORDER]
        catalog_upload_dir = temp_root / "catalog_upload"
        catalog_upload_dir.mkdir()
        for local_path in catalog_hdfs_files:
            shutil.copy2(local_path, catalog_upload_dir / local_path.name)
        store.upload_files_batch(catalog_upload_dir, HDFS_CATALOG_ROOT)
        append_log_line(events_path, {
            "timestamp_utc": utc_now(), "run_id": run_id, "event": "catalogue_published",
            "hdfs_catalog_root": HDFS_CATALOG_ROOT,
            "files": [local_path.name for local_path in catalog_hdfs_files],
            "all_passed": catalogue["validation"]["all_passed"],
        })

        # 9. Fresh HDFS listing/fsck and final event.
        _capture_hdfs_evidence(store, evidence_dir)
        for name in PRODUCT_ORDER:
            append_log_line(events_path, {
                "timestamp_utc": utc_now(), "run_id": run_id, "event": "product_readback_verified",
                "product": name, "passed": readback[name]["passed"],
                "record_count": readback[name]["record_count"],
                "hdfs_path": readback[name]["hdfs_path"],
                "sha256": metadata[name]["storage"]["sha256"],
                "action": publication_results[name]["action"],
            })
        append_log_line(events_path, {
            "timestamp_utc": utc_now(), "run_id": run_id, "event": "run_finished",
            "all_passed": catalogue["validation"]["all_passed"],
            "passed_products": [name for name in PRODUCT_ORDER if readback[name]["passed"]],
            "failed_products": [name for name in PRODUCT_ORDER if not readback[name]["passed"]],
            "evidence_dir": project_relative(evidence_dir),
        })

        print(json.dumps({
            "run_id": run_id,
            "products": {
                name: {
                    "rows": metadata[name]["record_count"],
                    "passed": readback[name]["passed"],
                    "sha256": metadata[name]["storage"]["sha256"],
                    "action": publication_results[name]["action"],
                }
                for name in PRODUCT_ORDER
            },
            "all_passed": catalogue["validation"]["all_passed"],
            "additional_datasets": sorted(catalogue["additional_datasets"]),
        }, indent=2, sort_keys=True))
        return 0 if catalogue["validation"]["all_passed"] else 1
    except Exception as exc:  # record failure honestly, then re-raise as failure exit
        append_log_line(events_path, {
            "timestamp_utc": utc_now(), "run_id": run_id, "event": "run_failed",
            "error_type": type(exc).__name__, "error": str(exc),
        })
        LOGGER.exception("T07 product publication failed", extra={"extra_fields": {"run_id": run_id}})
        raise
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
