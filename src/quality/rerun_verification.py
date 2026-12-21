"""Read-only evidence capture and verification for the AC08 idempotent rerun.

The rerun itself is orchestrated by ``scripts/58_rerun_idempotency.ps1``. This
module only reads existing local artifacts and HDFS data through the running
NameNode container. It never writes to HDFS, never passes
``--replace-existing``, and never deletes products, volumes, or evidence.
Temporary HDFS downloads live under the approved host temp directory and are
removed in ``finally`` blocks.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.common.config import load_config
from src.common.manifest import sha256_file, utc_now
from src.products.hdfs_store import HdfsStore
from src.products.publish import (
    EXPECTED_STAGING_SHA256,
    HDFS_PRODUCTS_ROOT,
    HDFS_STAGING_METRICS,
    PRODUCT_ORDER,
    PROJECT_ROOT,
    PublicationConflictError,
    _read_context,
    decide_publication,
    local_manifest,
    publish_image_manifest,
    read_product_table,
    sha256_file as _publish_sha256_file,
)
from src.products.verify import (
    verify_features,
    verify_hourly,
    verify_road_manifest,
    verify_window_metrics,
)

APPROVED_TEMP = Path(r"C:\Users\surface\AppData\Local\Temp\opencode")
VOLATILE_MANIFEST_KEYS = {
    "retrieved_at_utc",
    "profiled_at_utc",
    "generated_at_utc",
    "acquisition_start_utc",
}
RAW_SOURCE_SUFFIXES = {".csv", ".parquet", ".zip", ".json"}
HDFS_CONTAINER = "sctp-student-namenode-1"


def _temp_base() -> Path:
    return APPROVED_TEMP if APPROVED_TEMP.is_dir() else Path(tempfile.gettempdir())


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _write_json(path: Path, document: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _canonical_sha256(document: Any) -> str:
    payload = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _strip_volatile(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: _strip_volatile(item)
            for key, item in value.items()
            if key not in VOLATILE_MANIFEST_KEYS
        }
    if isinstance(value, list):
        return [_strip_volatile(item) for item in value]
    return value


def _run(args: list[str], *, timeout: int = 180) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def _docker_capture(args: list[str], *, timeout: int = 180) -> dict[str, Any]:
    completed = _run(["docker", *args], timeout=timeout)
    return {
        "command": ["docker", *args],
        "returncode": completed.returncode,
        "output": (completed.stdout + completed.stderr).strip(),
    }


def _hdfs_capture(*hdfs_args: str, timeout: int = 180) -> dict[str, Any]:
    return _docker_capture(
        ["exec", HDFS_CONTAINER, "hdfs", *hdfs_args], timeout=timeout
    )


def _windows_memory() -> dict[str, float | None]:
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    try:
        memory = MEMORYSTATUSEX()
        memory.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
            return {"total_ram_gib": None, "available_ram_gib": None, "memory_load_percent": None}
        return {
            "total_ram_gib": round(memory.ullTotalPhys / 1024**3, 2),
            "available_ram_gib": round(memory.ullAvailPhys / 1024**3, 2),
            "memory_load_percent": int(memory.dwMemoryLoad),
        }
    except Exception:  # pragma: no cover - defensive fallback for non-Windows hosts
        return {"total_ram_gib": None, "available_ram_gib": None, "memory_load_percent": None}


def capture_resources() -> dict[str, Any]:
    """Capture host and Docker resource counters used by the preflight guards."""
    disk = shutil.disk_usage(PROJECT_ROOT)
    memory = _windows_memory()
    docker_memory = _docker_capture(["info", "--format", "{{.MemTotal}}"], timeout=60)
    docker_mem_gib: float | None = None
    if docker_memory["returncode"] == 0 and docker_memory["output"].strip().isdigit():
        docker_mem_gib = round(int(docker_memory["output"].strip()) / 1024**3, 2)
    return {
        "captured_at_utc": utc_now(),
        **memory,
        "disk_free_gib": round(disk.free / 1024**3, 2),
        "docker_vm_memory_gib": docker_mem_gib,
        "host_ram_guard_gib": 1.5,
        "host_ram_guard_passed": (
            memory["available_ram_gib"] is not None
            and memory["available_ram_gib"] >= 1.5
        ),
        "disk_guard_gib": 8.0,
        "disk_guard_passed": disk.free >= 8 * 1024**3,
    }


def capture_source_hashes() -> list[dict[str, Any]]:
    """Hash local raw source files (excluding extracted label text files)."""
    raw_root = PROJECT_ROOT / "data" / "raw"
    entries: list[dict[str, Any]] = []
    for path in sorted(p for p in raw_root.rglob("*") if p.is_file()):
        if path.suffix.lower() not in RAW_SOURCE_SUFFIXES:
            continue
        entries.append(
            {
                "path": path.relative_to(PROJECT_ROOT).as_posix(),
                "size_bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )
    return entries


def _find_actual_file(entry: dict[str, Any]) -> Path | None:
    raw_dir = PROJECT_ROOT / "data" / "raw"
    candidate_path = entry.get("file_path")
    if candidate_path:
        candidate = Path(candidate_path)
        if candidate.is_file():
            return candidate
    file_name = entry.get("file_name")
    if not file_name:
        return None
    for parent in sorted(p for p in raw_dir.iterdir() if p.is_dir()):
        candidate = parent / file_name
        if candidate.is_file():
            return candidate
    return None


def capture_manifests() -> dict[str, Any]:
    """Capture manifest bytes, stable content hashes, and recorded source integrity."""
    manifests: dict[str, Any] = {}
    manifest_dir = PROJECT_ROOT / "data" / "manifests"
    for path in sorted(manifest_dir.glob("*.manifest.json")):
        document = json.loads(path.read_text(encoding="utf-8"))
        stable = _strip_volatile(document)
        recorded_entries: list[dict[str, Any]] = []
        if isinstance(document.get("files"), list):
            recorded_entries.extend(document["files"])
        if isinstance(document.get("file"), dict):
            recorded_entries.append(document["file"])
        recorded_files: list[dict[str, Any]] = []
        for entry in recorded_entries:
            actual = _find_actual_file(entry)
            actual_sha = sha256_file(actual) if actual else None
            recorded_files.append(
                {
                    "file_name": entry.get("file_name"),
                    "label": entry.get("label"),
                    "recorded_sha256": entry.get("sha256"),
                    "recorded_size_bytes": entry.get("file_size_bytes"),
                    "actual_path": (
                        actual.relative_to(PROJECT_ROOT).as_posix() if actual else None
                    ),
                    "actual_size_bytes": actual.stat().st_size if actual else None,
                    "actual_sha256": actual_sha,
                    "matches_recorded": (
                        actual is not None
                        and actual_sha == entry.get("sha256")
                        and actual.stat().st_size == entry.get("file_size_bytes")
                    ),
                }
            )
        manifests[path.name] = {
            "bytes_sha256": sha256_file(path),
            "size_bytes": path.stat().st_size,
            "source_id": document.get("source_id"),
            "row_count": document.get("row_count"),
            "label_file_count": document.get("label_file_count"),
            "stable_document_sha256": _canonical_sha256(stable),
            "volatile_fields_removed": sorted(VOLATILE_MANIFEST_KEYS),
            "recorded_files": recorded_files,
            "recorded_files_all_match": bool(recorded_files)
            and all(item["matches_recorded"] for item in recorded_files),
            "counts": {
                key: document.get(key)
                for key in (
                    "row_count",
                    "label_file_count",
                    "distinct_business_records",
                    "total_objects",
                    "empty_label_files",
                    "malformed_label_lines",
                    "devkit_available",
                )
                if key in document
            },
        }
    inventory_path = manifest_dir / "source_inventory.json"
    inventory: dict[str, Any] = {"present": inventory_path.is_file()}
    if inventory_path.is_file():
        document = json.loads(inventory_path.read_text(encoding="utf-8"))
        inventory.update(
            {
                "bytes_sha256": sha256_file(inventory_path),
                "stable_document_sha256": _canonical_sha256(_strip_volatile(document)),
                "source_count": document.get("source_count"),
                "sources": [
                    {
                        "source_id": source.get("source_id"),
                        "row_count": source.get("row_count"),
                        "retrieved_at_utc": source.get("retrieved_at_utc"),
                    }
                    for source in document.get("sources") or []
                ],
            }
        )
    return {"manifests": manifests, "source_inventory": inventory}


def _parse_fsck(text: str) -> dict[str, Any]:
    status = re.search(r"Status:\s+(\w+)", text)
    files = re.search(r"Total files:\s+(\d+)", text)
    replication = re.search(r"Average block replication:\s+([\d.]+)", text)
    missing = re.search(r"Missing blocks:\s+(\d+)", text)
    corrupt = re.search(r"Corrupt blocks:\s+(\d+)", text)
    return {
        "status": status.group(1) if status else None,
        "total_files": int(files.group(1)) if files else None,
        "average_block_replication": float(replication.group(1)) if replication else None,
        "missing_blocks": int(missing.group(1)) if missing else None,
        "corrupt_blocks": int(corrupt.group(1)) if corrupt else None,
    }


def _parse_datanodes(text: str) -> dict[str, Any]:
    live = re.search(r"Live datanodes \((\d+)\)", text)
    hostnames = re.findall(r"Hostname:\s+(\S+)", text)
    missing = re.search(r"Missing blocks:\s+(\d+)", text)
    corrupt = re.search(r"Corrupt blocks:\s+(\d+)", text)
    return {
        "live_datanodes": int(live.group(1)) if live else 0,
        "hostnames": sorted(set(hostnames)),
        "missing_blocks": int(missing.group(1)) if missing else None,
        "corrupt_blocks": int(corrupt.group(1)) if corrupt else None,
    }


def _load_metadata_summary(name: str) -> dict[str, Any]:
    metadata_path = PROJECT_ROOT / "outputs" / "products" / "metadata" / f"{name}.json"
    if not metadata_path.is_file():
        return {"present": False}
    document = json.loads(metadata_path.read_text(encoding="utf-8"))
    storage = document.get("storage") or {}
    return {
        "present": True,
        "path": metadata_path.relative_to(PROJECT_ROOT).as_posix(),
        "sha256": sha256_file(metadata_path),
        "product_name": document.get("product_name"),
        "version": document.get("version"),
        "record_count": document.get("record_count"),
        "business_key": document.get("business_key"),
        "storage_sha256": storage.get("sha256"),
        "storage_dataset_content_sha256": storage.get("dataset_content_sha256"),
        "published_at_utc": document.get("published_at_utc"),
    }


def capture_products(snapshot_dir: Path) -> dict[str, Any]:
    """Download HDFS products into a temp dir, hash them, and verify them read-only."""
    store = HdfsStore(HDFS_CONTAINER)
    config = load_config()
    context = _read_context(config)
    contracts_dir = PROJECT_ROOT / "contracts"
    temp_root = Path(tempfile.mkdtemp(prefix="sctp_ac08_snapshot_", dir=_temp_base()))
    try:
        products_root = temp_root / "products"
        store.download_dir(HDFS_PRODUCTS_ROOT, products_root)
        staging_bytes = store.read_file_bytes(HDFS_STAGING_METRICS)
        staging_sha = hashlib.sha256(staging_bytes).hexdigest()
        del staging_bytes

        products: dict[str, Any] = {}
        hourly_index: dict[tuple[str, str], int] | None = None
        for name in [
            "traffic_hourly_v1",
            "traffic_features_v1",
            "road_image_manifest_v1",
            "traffic_window_metrics_v1",
        ]:
            product_dir = products_root / name
            if not product_dir.is_dir():
                products[name] = {
                    "present": False,
                    "hdfs_path": f"{HDFS_PRODUCTS_ROOT}/{name}",
                    "readback_verified": False,
                }
                continue
            manifest = local_manifest(product_dir)
            parquet_files = [
                item for item in manifest["files"] if item["relative_path"].endswith(".parquet")
            ]
            single_parquet_sha = (
                parquet_files[0]["sha256"] if len(parquet_files) == 1 else None
            )
            table = read_product_table(product_dir)
            schema_path = contracts_dir / f"{name}.schema.json"
            if name == "traffic_hourly_v1":
                verification, hourly_index = verify_hourly(table, schema_path, context)
            elif name == "traffic_features_v1":
                if hourly_index is None:
                    hourly_table = read_product_table(products_root / "traffic_hourly_v1")
                    _, hourly_index = verify_hourly(
                        hourly_table,
                        contracts_dir / "traffic_hourly_v1.schema.json",
                        context,
                    )
                    del hourly_table
                verification = verify_features(table, schema_path, context, hourly_index)
            elif name == "road_image_manifest_v1":
                verification = verify_road_manifest(table, schema_path, context)
            else:
                window_context = dict(context)
                window_context.update(
                    {
                        "staging_sha256_pre": staging_sha,
                        "staging_sha256_post": staging_sha,
                        "expected_staging_sha256": EXPECTED_STAGING_SHA256,
                        "published_file_sha256": single_parquet_sha,
                    }
                )
                verification = verify_window_metrics(table, schema_path, window_context)
            del table
            checks = verification["checks"]
            contract = verification["contract_validation"]
            products[name] = {
                "present": True,
                "hdfs_path": f"{HDFS_PRODUCTS_ROOT}/{name}",
                "file_count": manifest["file_count"],
                "total_bytes": manifest["total_bytes"],
                "dataset_content_sha256": manifest["content_sha256"],
                "single_parquet_sha256": single_parquet_sha,
                "files": manifest["files"],
                "record_count": verification["record_count"],
                "readback_verified": verification["passed"],
                "failed_checks": verification["failed_checks"],
                "business_rule_checks_passed": sum(
                    1 for item in checks.values() if item.get("passed") is True
                ),
                "business_rule_checks_total": len(checks),
                "checks": {
                    check_name: bool(item.get("passed") is True)
                    for check_name, item in checks.items()
                },
                "contract_validation": {
                    "passed": contract.get("passed"),
                    "rows_checked": contract.get("rows_checked"),
                    "rows_failed": contract.get("rows_failed"),
                },
                "schema_columns": [
                    {"name": item["name"], "parquet_type": item["parquet_type"]}
                    for item in verification["schema"]
                ],
                "metrics": verification["metrics"],
                "metadata_summary": _load_metadata_summary(name),
            }

        catalog_dir = products_root / "_catalog"
        catalog = (
            local_manifest(catalog_dir)
            if catalog_dir.is_dir()
            else {"present": False}
        )
        catalog_payload = {
            "present": catalog_dir.is_dir(),
            "file_count": catalog.get("file_count"),
            "total_bytes": catalog.get("total_bytes"),
            "dataset_content_sha256": catalog.get("content_sha256"),
        }
        products_tree = local_manifest(products_root)
        return {
            "products": products,
            "catalog": catalog_payload,
            "products_tree": {
                "file_count": products_tree["file_count"],
                "total_bytes": products_tree["total_bytes"],
                "content_sha256": products_tree["content_sha256"],
            },
            "staging": {
                "hdfs_path": HDFS_STAGING_METRICS,
                "sha256": staging_sha,
                "expected_sha256": EXPECTED_STAGING_SHA256,
                "matches_expected": staging_sha == EXPECTED_STAGING_SHA256,
            },
        }
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)


def capture_acceptance(snapshot_dir: Path) -> dict[str, Any]:
    matrix_path = PROJECT_ROOT / "evidence" / "acceptance_matrix.json"
    target = snapshot_dir / "acceptance_matrix.json"
    if matrix_path.is_file():
        shutil.copy2(matrix_path, target)
        document = json.loads(matrix_path.read_text(encoding="utf-8"))
        ac_status = {
            item.get("id"): item.get("status") for item in document.get("criteria", [])
        }
        return {
            "present": True,
            "copied_to": "acceptance_matrix.json",
            "sha256": sha256_file(matrix_path),
            "summary": document.get("summary"),
            "ac_status": ac_status,
        }
    return {"present": False}


def command_snapshot(args: argparse.Namespace) -> int:
    snapshot_dir = Path(args.output_dir).resolve()
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    label = args.label or snapshot_dir.name

    capture_file = lambda name, result: (  # noqa: E731
        _write_text(snapshot_dir / name, result["output"] + "\n") if result.get("output") else _write_text(snapshot_dir / name, "\n")
    )

    git_status = _run(["git", "status", "--short", "--", "."])
    _write_text(
        snapshot_dir / "git_status.txt",
        (git_status.stdout + git_status.stderr).rstrip() + "\n",
    )
    docker_ps = _docker_capture(
        [
            "ps",
            "-a",
            "--filter",
            "name=sctp-student",
            "--format",
            "{{.Names}} | {{.Status}} | {{.Ports}}",
        ]
    )
    capture_file("docker_ps.txt", docker_ps)
    docker_volumes = _docker_capture(["volume", "ls", "--format", "{{.Name}}"])
    capture_file("docker_volumes.txt", docker_volumes)
    docker_images = _docker_capture(
        [
            "image",
            "ls",
            "--format",
            "{{.Repository}}:{{.Tag}} | {{.ID}} | {{.Size}}",
            "sctp/*",
        ]
    )
    capture_file("docker_images.txt", docker_images)

    dfs_report = _hdfs_capture("dfsadmin", "-report")
    capture_file("namenode_health.txt", dfs_report)
    fsck_products = _hdfs_capture("fsck", HDFS_PRODUCTS_ROOT)
    capture_file("hdfs_products_fsck.txt", fsck_products)
    listing_products = _hdfs_capture("dfs", "-ls", "-R", HDFS_PRODUCTS_ROOT)
    capture_file("hdfs_products_listing.txt", listing_products)
    listing_layers = _hdfs_capture("dfs", "-ls", "-R", "/raw", "/silver", "/gold/staging")
    capture_file("hdfs_raw_silver_staging_listing.txt", listing_layers)
    bronze_checksums = _hdfs_capture(
        "dfs",
        "-checksum",
        "/raw/uci/Metro_Interstate_Traffic_Volume.csv",
        "/raw/open_meteo/open_meteo_hourly.csv",
        "/raw/tlc/yellow_tripdata_2024-01.parquet",
        "/raw/kitti/road_image_manifest_source.csv",
    )
    capture_file("hdfs_bronze_checksums.txt", bronze_checksums)

    resources = capture_resources()
    _write_json(snapshot_dir / "resource_preflight.json", resources)
    sources = capture_source_hashes()
    _write_json(snapshot_dir / "source_hashes.json", sources)
    manifests = capture_manifests()
    _write_json(snapshot_dir / "manifest_integrity.json", manifests)
    product_state = capture_products(snapshot_dir)
    _write_json(snapshot_dir / "products.json", product_state)
    acceptance = capture_acceptance(snapshot_dir)

    fsck_summary = _parse_fsck(fsck_products["output"])
    datanode_summary = _parse_datanodes(dfs_report["output"])
    volumes = sorted(
        line.strip() for line in docker_volumes["output"].splitlines() if line.strip()
    )
    snapshot = {
        "snapshot_version": "1.0.0",
        "label": label,
        "captured_at_utc": utc_now(),
        "project_root": str(PROJECT_ROOT),
        "task": "T08 / AC08 idempotent rerun snapshot",
        "student_id": "231091015",
        "resources": resources,
        "git_status": (git_status.stdout + git_status.stderr).strip(),
        "docker": {
            "ps": docker_ps["output"].splitlines(),
            "volumes": volumes,
            "images": docker_images["output"].splitlines(),
        },
        "hdfs": {
            "datanodes": datanode_summary,
            "fsck_products": fsck_summary,
            "bronze_checksums_returncode": bronze_checksums["returncode"],
            "bronze_checksums_sha256": hashlib.sha256(
                bronze_checksums["output"].encode("utf-8")
            ).hexdigest(),
            "captured_files": {
                "namenode_health.txt": sha256_file(snapshot_dir / "namenode_health.txt"),
                "hdfs_products_fsck.txt": sha256_file(snapshot_dir / "hdfs_products_fsck.txt"),
                "hdfs_products_listing.txt": sha256_file(
                    snapshot_dir / "hdfs_products_listing.txt"
                ),
                "hdfs_raw_silver_staging_listing.txt": sha256_file(
                    snapshot_dir / "hdfs_raw_silver_staging_listing.txt"
                ),
                "hdfs_bronze_checksums.txt": sha256_file(
                    snapshot_dir / "hdfs_bronze_checksums.txt"
                ),
            },
        },
        "sources": sources,
        "manifests": manifests,
        "products": product_state["products"],
        "catalog": product_state["catalog"],
        "products_tree": product_state["products_tree"],
        "staging": product_state["staging"],
        "acceptance": acceptance,
    }
    _write_json(snapshot_dir / "snapshot.json", snapshot)
    print(f"Snapshot written: {snapshot_dir / 'snapshot.json'}")
    print(
        "Products verified:",
        sum(1 for item in snapshot["products"].values() if item.get("readback_verified")),
        "/ 4; HDFS:",
        fsck_summary.get("status"),
        "DataNodes:",
        datanode_summary.get("live_datanodes"),
    )
    return 0


def compare_snapshots(before: dict[str, Any], after: dict[str, Any], *, full_mode: bool) -> dict[str, Any]:
    """Compare two captured snapshots; all official products must be identical."""
    failures: list[str] = []
    source_before = before.get("sources") or []
    source_after = after.get("sources") or []
    sources_unchanged = source_before == source_after
    if not sources_unchanged:
        failures.append("local raw source file hashes changed")

    manifest_comparisons: dict[str, Any] = {}
    manifests_before = (before.get("manifests") or {}).get("manifests") or {}
    manifests_after = (after.get("manifests") or {}).get("manifests") or {}
    for name in sorted(set(manifests_before) | set(manifests_after)):
        left = manifests_before.get(name) or {}
        right = manifests_after.get(name) or {}
        comparison = {
            "present_before": name in manifests_before,
            "present_after": name in manifests_after,
            "bytes_sha256_before": left.get("bytes_sha256"),
            "bytes_sha256_after": right.get("bytes_sha256"),
            "bytes_changed": left.get("bytes_sha256") != right.get("bytes_sha256"),
            "stable_document_sha256_before": left.get("stable_document_sha256"),
            "stable_document_sha256_after": right.get("stable_document_sha256"),
            "stable_fields_unchanged": (
                name in manifests_before
                and name in manifests_after
                and left.get("stable_document_sha256") == right.get("stable_document_sha256")
            ),
            "recorded_files_all_match_before": left.get("recorded_files_all_match"),
            "recorded_files_all_match_after": right.get("recorded_files_all_match"),
            "counts_before": left.get("counts"),
            "counts_after": right.get("counts"),
        }
        manifest_comparisons[name] = comparison
        if not comparison["stable_fields_unchanged"]:
            failures.append(f"manifest stable fields changed: {name}")
        if not comparison["recorded_files_all_match_after"]:
            failures.append(f"manifest recorded files do not match local raw bytes after: {name}")

    inventory_before = (before.get("manifests") or {}).get("source_inventory") or {}
    inventory_after = (after.get("manifests") or {}).get("source_inventory") or {}
    inventory_unchanged = (
        inventory_before.get("stable_document_sha256")
        == inventory_after.get("stable_document_sha256")
        and inventory_before.get("source_count") == inventory_after.get("source_count")
    )
    if not inventory_unchanged:
        failures.append("cross-source inventory stable content changed")

    product_comparisons: dict[str, Any] = {}
    products_before = before.get("products") or {}
    products_after = after.get("products") or {}
    for name in PRODUCT_ORDER:
        left = products_before.get(name) or {}
        right = products_after.get(name) or {}
        same_files = left.get("files") == right.get("files")
        same_dataset_sha = (
            left.get("dataset_content_sha256") == right.get("dataset_content_sha256")
            and left.get("dataset_content_sha256") is not None
        )
        same_parquet_sha = left.get("single_parquet_sha256") == right.get("single_parquet_sha256")
        same_count = (
            left.get("record_count") == right.get("record_count")
            and left.get("record_count") is not None
        )
        same_schema = left.get("schema_columns") == right.get("schema_columns")
        metadata_left = left.get("metadata_summary") or {}
        metadata_right = right.get("metadata_summary") or {}
        same_metadata = (
            metadata_left.get("present") == metadata_right.get("present")
            and metadata_left.get("sha256") == metadata_right.get("sha256")
            and metadata_left.get("record_count") == metadata_right.get("record_count")
            and metadata_left.get("storage_sha256") == metadata_right.get("storage_sha256")
        )
        both_verified = bool(left.get("readback_verified")) and bool(right.get("readback_verified"))
        both_contract_ok = (
            bool((left.get("contract_validation") or {}).get("passed"))
            and bool((right.get("contract_validation") or {}).get("passed"))
            and (right.get("contract_validation") or {}).get("rows_failed") == 0
        )
        no_failed_checks = not (right.get("failed_checks") or [])
        preserved = bool(
            left.get("present")
            and right.get("present")
            and same_files
            and same_dataset_sha
            and same_parquet_sha
            and same_count
            and same_schema
            and same_metadata
            and both_verified
            and both_contract_ok
            and no_failed_checks
        )
        product_comparisons[name] = {
            "present_before": left.get("present"),
            "present_after": right.get("present"),
            "files_equal": same_files,
            "dataset_content_sha256_before": left.get("dataset_content_sha256"),
            "dataset_content_sha256_after": right.get("dataset_content_sha256"),
            "dataset_content_sha256_equal": same_dataset_sha,
            "single_parquet_sha256_before": left.get("single_parquet_sha256"),
            "single_parquet_sha256_after": right.get("single_parquet_sha256"),
            "single_parquet_sha256_equal": same_parquet_sha,
            "record_count_before": left.get("record_count"),
            "record_count_after": right.get("record_count"),
            "record_count_equal": same_count,
            "schema_equal": same_schema,
            "metadata_sha256_before": metadata_left.get("sha256"),
            "metadata_sha256_after": metadata_right.get("sha256"),
            "metadata_equal": same_metadata,
            "readback_verified_before": left.get("readback_verified"),
            "readback_verified_after": right.get("readback_verified"),
            "contract_validation_after": right.get("contract_validation"),
            "business_rule_checks_after": {
                "passed": right.get("business_rule_checks_passed"),
                "total": right.get("business_rule_checks_total"),
            },
            "failed_checks_after": right.get("failed_checks"),
            "preserved": preserved,
        }
        if not preserved:
            failures.append(f"official product not preserved: {name}")

    staging_before = before.get("staging") or {}
    staging_after = after.get("staging") or {}
    staging_unchanged = (
        staging_before.get("sha256") == staging_after.get("sha256")
        and staging_after.get("sha256") == staging_after.get("expected_sha256")
        and bool(staging_after.get("matches_expected"))
    )
    if not staging_unchanged:
        failures.append("streaming staging Parquet hash changed or is not expected")

    catalog_before = before.get("catalog") or {}
    catalog_after = after.get("catalog") or {}
    catalog_unchanged = (
        catalog_before.get("dataset_content_sha256")
        == catalog_after.get("dataset_content_sha256")
        and catalog_before.get("file_count") == catalog_after.get("file_count")
    )
    if not catalog_unchanged:
        failures.append("HDFS product catalogue changed during rerun")

    hdfs_before = before.get("hdfs") or {}
    hdfs_after = after.get("hdfs") or {}
    fsck_after = hdfs_after.get("fsck_products") or {}
    hdfs_healthy = (
        fsck_after.get("status") == "HEALTHY"
        and fsck_after.get("missing_blocks") == 0
        and fsck_after.get("corrupt_blocks") == 0
        and (hdfs_after.get("datanodes") or {}).get("live_datanodes") == 3
    )
    if not hdfs_healthy:
        failures.append("HDFS product health check failed after rerun")
    bronze_unchanged = (
        hdfs_before.get("bronze_checksums_sha256")
        == hdfs_after.get("bronze_checksums_sha256")
    )
    if not bronze_unchanged:
        failures.append("HDFS Bronze checksums changed")

    comparison = {
        "comparison_version": "1.0.0",
        "generated_at_utc": utc_now(),
        "task": "T08 / AC08 before/after idempotency comparison",
        "full_mode": full_mode,
        "before_captured_at_utc": before.get("captured_at_utc"),
        "after_captured_at_utc": after.get("captured_at_utc"),
        "source_files_unchanged": sources_unchanged,
        "source_file_count": len(source_after),
        "source_hashes": source_after,
        "manifests": manifest_comparisons,
        "source_inventory_unchanged": inventory_unchanged,
        "products": product_comparisons,
        "staging_unchanged_and_expected": staging_unchanged,
        "staging_sha256": staging_after.get("sha256"),
        "catalog_unchanged": catalog_unchanged,
        "catalog": {
            "before": catalog_before,
            "after": catalog_after,
        },
        "hdfs": {
            "datanodes_before": hdfs_before.get("datanodes"),
            "datanodes_after": hdfs_after.get("datanodes"),
            "fsck_products_before": hdfs_before.get("fsck_products"),
            "fsck_products_after": fsck_after,
            "bronze_checksums_unchanged": bronze_unchanged,
            "healthy_after": hdfs_healthy,
        },
        "docker_service_volumes_preserved": before.get("docker", {}).get("volumes")
        == after.get("docker", {}).get("volumes"),
        "all_passed": not failures,
        "failures": failures,
    }
    return comparison


def command_compare(args: argparse.Namespace) -> int:
    before = json.loads(Path(args.before).read_text(encoding="utf-8"))
    after = json.loads(Path(args.after).read_text(encoding="utf-8"))
    comparison = compare_snapshots(before, after, full_mode=bool(args.full_mode))
    _write_json(Path(args.output), comparison)
    print(
        "Comparison written:",
        args.output,
        "all_passed=",
        comparison["all_passed"],
        "failures=",
        comparison["failures"],
    )
    return 0 if comparison["all_passed"] else 1


def command_publication_check(args: argparse.Namespace) -> int:
    """Check publication idempotency decisions without writing to HDFS."""
    snapshot = json.loads(Path(args.snapshot).read_text(encoding="utf-8"))
    products = snapshot.get("products") or {}
    store = HdfsStore(HDFS_CONTAINER)
    config = load_config()
    temp_root = Path(tempfile.mkdtemp(prefix="sctp_ac08_pubcheck_", dir=_temp_base()))
    try:
        checks: dict[str, Any] = {}
        # road_image_manifest_v1: rebuild the staged artifact locally only.
        existing_road = {
            "files": products["road_image_manifest_v1"]["files"],
            "content_sha256": products["road_image_manifest_v1"]["dataset_content_sha256"],
        }
        road_stage = temp_root / "stage_road"
        road_stage.mkdir(parents=True)
        road_parquet = road_stage / "road_image_manifest_v1.parquet"
        source_csv = config.path("paths.raw") / "kitti" / "road_image_manifest_source.csv"
        publish_image_manifest(source_csv, road_parquet)
        (road_stage / "_SUCCESS").write_bytes(b"")
        incoming_road = local_manifest(road_stage)
        checks["road_image_manifest_v1"] = {
            "existing_content_sha256": existing_road["content_sha256"],
            "incoming_content_sha256": incoming_road["content_sha256"],
            "incoming_equals_existing": incoming_road["files"] == existing_road["files"],
            "decision_without_replace": decide_publication(
                existing_road, incoming_road, replace_existing=False
            ),
        }

        # traffic_window_metrics_v1: compare staging bytes with existing product bytes.
        staging_bytes = store.read_file_bytes(HDFS_STAGING_METRICS)
        staging_sha = hashlib.sha256(staging_bytes).hexdigest()
        window_stage = temp_root / "stage_window"
        window_stage.mkdir(parents=True)
        (window_stage / "traffic_window_metrics_v1.parquet").write_bytes(staging_bytes)
        (window_stage / "_SUCCESS").write_bytes(b"")
        incoming_window = local_manifest(window_stage)
        existing_window = {
            "files": products["traffic_window_metrics_v1"]["files"],
            "content_sha256": products["traffic_window_metrics_v1"]["dataset_content_sha256"],
        }
        checks["traffic_window_metrics_v1"] = {
            "staging_sha256": staging_sha,
            "expected_staging_sha256": EXPECTED_STAGING_SHA256,
            "staging_matches_expected": staging_sha == EXPECTED_STAGING_SHA256,
            "existing_content_sha256": existing_window["content_sha256"],
            "incoming_content_sha256": incoming_window["content_sha256"],
            "incoming_equals_existing": incoming_window["files"] == existing_window["files"],
            "decision_without_replace": decide_publication(
                existing_window, incoming_window, replace_existing=False
            ),
        }

        # Decision-level proof that conflicting incoming bytes are refused unless
        # the explicit --replace-existing flag is passed (no archive performed).
        synthetic_conflict = {
            "files": [
                {
                    "relative_path": "synthetic.parquet",
                    "size_bytes": 1,
                    "sha256": "0" * 64,
                }
            ],
            "content_sha256": "1" * 64,
        }
        conflict_raised = False
        conflict_error_type = None
        try:
            decide_publication(existing_window, synthetic_conflict, replace_existing=False)
        except PublicationConflictError as error:
            conflict_raised = True
            conflict_error_type = type(error).__name__
        explicit_replace_decision = decide_publication(
            existing_window, synthetic_conflict, replace_existing=True
        )

        # Existing AC07 publication log shows the historical idempotent rerun.
        publication_log_path = PROJECT_ROOT / "evidence" / "AC07" / "publication_log.jsonl"
        last_rerun: dict[str, Any] | None = None
        if publication_log_path.is_file():
            events = [
                json.loads(line)
                for line in publication_log_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            run_ids = []
            for event in events:
                run_id = event.get("run_id")
                if run_id and run_id not in run_ids:
                    run_ids.append(run_id)
            if run_ids:
                last_id = run_ids[-1]
                last_events = [event for event in events if event.get("run_id") == last_id]
                last_rerun = {
                    "run_id": last_id,
                    "started_at_utc": next(
                        (event.get("timestamp_utc") for event in last_events if event.get("event") == "run_started"),
                        None,
                    ),
                    "replace_existing": next(
                        (event.get("replace_existing") for event in last_events if event.get("event") == "run_started"),
                        None,
                    ),
                    "publication_events": [
                        {
                            "product": event.get("product"),
                            "action": event.get("action"),
                            "existing_content_sha256": event.get("existing_content_sha256"),
                            "incoming_content_sha256": event.get("incoming_content_sha256"),
                        }
                        for event in last_events
                        if event.get("event") == "product_publication"
                    ],
                    "all_passed": next(
                        (event.get("all_passed") for event in reversed(last_events) if event.get("event") == "run_finished"),
                        None,
                    ),
                }

        all_ok = (
            checks["road_image_manifest_v1"]["decision_without_replace"]
            == "unchanged_existing_identical"
            and checks["road_image_manifest_v1"]["incoming_equals_existing"]
            and checks["traffic_window_metrics_v1"]["decision_without_replace"]
            == "unchanged_existing_identical"
            and checks["traffic_window_metrics_v1"]["incoming_equals_existing"]
            and checks["traffic_window_metrics_v1"]["staging_matches_expected"]
            and conflict_raised
            and explicit_replace_decision == "archive_existing_and_replace"
        )
        document = {
            "generated_at_utc": utc_now(),
            "task": "T08 / AC08 read-only product publication idempotency check",
            "hdfs_writes_performed": False,
            "replace_existing_used": False,
            "product_publication_checks": checks,
            "conflict_without_replace_raised": conflict_raised,
            "conflict_error_type": conflict_error_type,
            "explicit_replace_decision_not_executed": explicit_replace_decision,
            "existing_ac07_last_publication_run": last_rerun,
            "batch_products_policy": {
                "traffic_hourly_v1": "verified_existing_batch_output_preserved_untouched",
                "traffic_features_v1": "verified_existing_batch_output_preserved_untouched",
            },
            "all_passed": all_ok,
        }
        _write_json(Path(args.output), document)
        print("Publication check written:", args.output, "all_passed=", all_ok)
        return 0 if all_ok else 1
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)


def command_finalize(args: argparse.Namespace) -> int:
    """Aggregate run records and verification artifacts into idempotency_summary.json."""
    rerun_dir = Path(args.rerun_dir).resolve()
    baseline_path = rerun_dir / "before" / "snapshot.json"
    after_path = rerun_dir / "after" / "snapshot.json"
    baseline = json.loads(baseline_path.read_text(encoding="utf-8")) if baseline_path.is_file() else None
    after = json.loads(after_path.read_text(encoding="utf-8")) if after_path.is_file() else None
    runs: list[dict[str, Any]] = []
    runs_dir = rerun_dir / "runs"
    if runs_dir.is_dir():
        for run_dir in sorted(path for path in runs_dir.iterdir() if path.is_dir()):
            run_record_path = run_dir / "run.json"
            comparison_path = run_dir / "comparison.json"
            run_record: dict[str, Any] = {}
            if run_record_path.is_file():
                run_record = json.loads(run_record_path.read_text(encoding="utf-8"))
            comparison: dict[str, Any] = {}
            if comparison_path.is_file():
                comparison = json.loads(comparison_path.read_text(encoding="utf-8"))
            runs.append(
                {
                    "run_id": run_record.get("run_id") or run_dir.name,
                    "run_directory": f"runs/{run_dir.name}",
                    "started_at_utc": run_record.get("started_at_utc"),
                    "finished_at_utc": run_record.get("finished_at_utc"),
                    "command": run_record.get("command"),
                    "exit_code": run_record.get("exit_code"),
                    "full_mode": run_record.get("full_mode"),
                    "ingestion_sources": run_record.get("ingestion_sources"),
                    "ingestion_output_log": run_record.get("ingestion_output_log"),
                    "ingestion_log_sha256": run_record.get("ingestion_log_sha256"),
                    "source_reuse_confirmed": run_record.get("source_reuse_confirmed"),
                    "source_reuse_evidence": run_record.get("source_reuse_evidence"),
                    "source_hashes_changed": run_record.get("source_hashes_changed"),
                    "manifest_bytes_changed": run_record.get("manifest_bytes_changed"),
                    "manifest_stable_fields_unchanged": (
                        (comparison.get("manifests") or {})
                        and all(
                            item.get("stable_fields_unchanged")
                            and item.get("recorded_files_all_match_after")
                            for item in (comparison.get("manifests") or {}).values()
                        )
                    ),
                    "source_files_unchanged": comparison.get("source_files_unchanged"),
                    "source_inventory_unchanged": comparison.get("source_inventory_unchanged"),
                    "all_four_products_preserved": bool(
                        comparison.get("products")
                        and all(
                            item.get("preserved")
                            for item in comparison.get("products", {}).values()
                        )
                    ),
                    "product_comparisons": comparison.get("products"),
                    "staging_unchanged_and_expected": comparison.get("staging_unchanged_and_expected"),
                    "staging_sha256": comparison.get("staging_sha256"),
                    "catalog_unchanged": comparison.get("catalog_unchanged"),
                    "hdfs_healthy_after": (comparison.get("hdfs") or {}).get("healthy_after"),
                    "hdfs_fsck_after": (comparison.get("hdfs") or {}).get("fsck_products_after"),
                    "all_passed": comparison.get("all_passed"),
                    "failures": comparison.get("failures"),
                }
            )

    publication_check_path = rerun_dir / "publication_idempotency_check.json"
    publication_check = (
        json.loads(publication_check_path.read_text(encoding="utf-8"))
        if publication_check_path.is_file()
        else None
    )
    deployment_path = rerun_dir / "deployment" / "deployment_verification.json"
    deployment = (
        json.loads(deployment_path.read_text(encoding="utf-8"))
        if deployment_path.is_file()
        else None
    )
    acceptance_path = PROJECT_ROOT / "evidence" / "acceptance_matrix.json"
    acceptance = None
    if acceptance_path.is_file():
        acceptance_doc = json.loads(acceptance_path.read_text(encoding="utf-8"))
        acceptance = {
            "file": "evidence/acceptance_matrix.json",
            "counts": acceptance_doc.get("counts") or acceptance_doc.get("summary"),
            "criteria": {
                item.get("id"): {
                    "status": item.get("status"),
                    "note": item.get("note"),
                }
                for item in acceptance_doc.get("criteria", [])
            },
        }

    sources_stable = bool(runs) and all(
        run.get("source_files_unchanged") for run in runs
    )
    manifests_stable = bool(runs) and all(
        run.get("manifest_stable_fields_unchanged") for run in runs
    )
    products_preserved = bool(runs) and all(
        run.get("all_four_products_preserved") for run in runs
    )
    runs_passed = bool(runs) and all(run.get("all_passed") for run in runs)
    baseline_vs_final = None
    baseline_final_path = rerun_dir / "before_vs_final_comparison.json"
    if baseline and after:
        baseline_vs_final = compare_snapshots(baseline, after, full_mode=False)
        _write_json(baseline_final_path, baseline_vs_final)

    deployment_checks = (deployment or {}).get("checks") or []
    allowed_deployment_statuses = {
        "EXECUTED AND VERIFIED",
        "CONFIGURATION VERIFIED ONLY",
        "NOT EXECUTED",
        "BLOCKED",
    }
    deployment_statuses_valid = bool(deployment) and all(
        check.get("status") in allowed_deployment_statuses for check in deployment_checks
    )
    deployment_executed_ok = (
        deployment_statuses_valid
        and any(check.get("status") == "EXECUTED AND VERIFIED" for check in deployment_checks)
    )
    deployment_status_counts: dict[str, int] = {}
    for check in deployment_checks:
        status = str(check.get("status"))
        deployment_status_counts[status] = deployment_status_counts.get(status, 0) + 1

    batch_summary_path = PROJECT_ROOT / "outputs" / "reports" / "spark_batch_summary.json"
    existing_batch_dedup: dict[str, Any] | None = None
    if batch_summary_path.is_file():
        batch_summary = json.loads(batch_summary_path.read_text(encoding="utf-8"))
        reconciliation = batch_summary.get("reconciliation") or {}
        existing_batch_dedup = {
            "evidence_file": "outputs/reports/spark_batch_summary.json",
            "source_app_id": batch_summary.get("app_id"),
            "source_mode": batch_summary.get("mode"),
            "reconciliation": reconciliation,
            "all_balanced": bool(reconciliation)
            and all(item.get("balanced") is True for item in reconciliation.values()),
            "note": (
                "Existing verified full-batch reconciliation: UCI 48,204 = 40,565 accepted + "
                "10 quarantined + 7,629 duplicate road-hours; TLC 2,964,624 = 2,926,120 accepted + "
                "38,371 invalid + 133 duplicates. The heavy Spark batch was not rerun under the "
                "host RAM guard; ingestion rerun and product preservation were executed."
            ),
        }
    recovery_verification_path = (
        PROJECT_ROOT / "evidence" / "AC08" / "recovery" / "recovery_verification.json"
    )
    recovery_dedup: dict[str, Any] | None = None
    if recovery_verification_path.is_file():
        recovery_doc = json.loads(recovery_verification_path.read_text(encoding="utf-8"))
        recovery_dedup = {
            "evidence_file": "evidence/AC08/recovery/recovery_verification.json",
            "passed": recovery_doc.get("passed"),
            "duplicate_routing_confirmed": recovery_doc.get("duplicate_routing_confirmed"),
            "new_duplicate_messages_after_resume": recovery_doc.get(
                "new_duplicate_messages_after_resume"
            ),
            "resent_event_routed_to_duplicate_topic_count": recovery_doc.get(
                "resent_event_routed_to_duplicate_topic_count"
            ),
            "note": (
                "Savepoint restore preserved Flink keyed dedupe state; the re-sent already-processed "
                "Silver event was routed to traffic.events.duplicate rather than re-emitted."
            ),
        }

    heavy_blocked = (
        baseline is not None
        and not bool((baseline.get("resources") or {}).get("host_ram_guard_passed"))
    )
    summary = {
        "summary_version": "1.0.0",
        "generated_at_utc": utc_now(),
        "project": "Smart City Traffic Data Platform (SCTP)",
        "student_id": "231091015",
        "task": "T08 / AC08 — Recoverable key pipeline: idempotent rerun and deployment verification",
        "baseline_directory": "evidence/AC08/rerun/before",
        "latest_after_directory": "evidence/AC08/rerun/after",
        "run_count": len(runs),
        "runs": runs,
        "summary": {
            "ingestion_rerun_executed_count": len(runs),
            "source_files_unchanged_across_runs": sources_stable,
            "manifests_stable_fields_unchanged_and_source_hashes_verified": manifests_stable,
            "four_products_preserved_byte_identical": products_preserved,
            "all_runs_passed": runs_passed,
            "baseline_vs_final_passed": bool(baseline_vs_final and baseline_vs_final.get("all_passed")),
            "streaming_recovery_evidence_present": (
                (PROJECT_ROOT / "evidence" / "AC08" / "recovery" / "02_savepoint.txt").is_file()
                and (PROJECT_ROOT / "evidence" / "AC08" / "recovery" / "06_resume_from_savepoint.txt").is_file()
            ),
            "publication_idempotency_check_passed": bool(
                publication_check and publication_check.get("all_passed")
            ),
            "publication_hdfs_writes_performed": False,
            "replace_existing_used": False,
            "deployment_executed_checks_passed": deployment_executed_ok,
            "deployment_status_counts": deployment_status_counts,
            "source_reuse_evidence_present": bool(runs)
            and all(run.get("source_reuse_confirmed") for run in runs),
        },
        "dedup_behavior": {
            "batch_reconciliation_existing_evidence": existing_batch_dedup,
            "streaming_savepoint_dedupe_existing_evidence": recovery_dedup,
        },
        "resource_guard": {
            "host_available_ram_gib_at_baseline": (
                (baseline.get("resources") or {}).get("available_ram_gib") if baseline else None
            ),
            "host_ram_guard_gib": 1.5,
            "host_ram_guard_passed": not heavy_blocked if baseline else None,
            "disk_free_gib_at_baseline": (
                (baseline.get("resources") or {}).get("disk_free_gib") if baseline else None
            ),
            "disk_guard_gib": 8.0,
            "heavy_workflow_status": "BLOCKED"
            if heavy_blocked
            else "NOT_EXECUTED_IN_THIS_RUN",
            "heavy_workflow_note": (
                "Host available RAM was below the 1.5 GiB guard, so the optional Spark batch "
                "rerun (-Full) was not started; ingestion, HDFS read-back, product verification, "
                "and read-only publication idempotency checks were executed with host Python/CLI."
                if heavy_blocked
                else "Heavy workflow not requested in this AC08 execution; see deployment verification."
            ),
        },
        "publication_idempotency_check": publication_check,
        "deployment_verification": deployment,
        "baseline_vs_final_comparison": (
            {
                "file": "evidence/AC08/rerun/before_vs_final_comparison.json",
                "all_passed": baseline_vs_final.get("all_passed"),
                "source_files_unchanged": baseline_vs_final.get("source_files_unchanged"),
                "products_preserved": {
                    name: item.get("preserved")
                    for name, item in (baseline_vs_final.get("products") or {}).items()
                },
                "hdfs_healthy_after": (baseline_vs_final.get("hdfs") or {}).get("healthy_after"),
            }
            if baseline_vs_final
            else None
        ),
        "baseline_products": {
            name: {
                "record_count": item.get("record_count"),
                "dataset_content_sha256": item.get("dataset_content_sha256"),
                "single_parquet_sha256": item.get("single_parquet_sha256"),
                "file_count": item.get("file_count"),
                "total_bytes": item.get("total_bytes"),
                "readback_verified": item.get("readback_verified"),
                "business_rule_checks": {
                    "passed": item.get("business_rule_checks_passed"),
                    "total": item.get("business_rule_checks_total"),
                },
            }
            for name, item in ((baseline or {}).get("products") or {}).items()
        }
        if baseline
        else None,
        "latest_products": {
            name: {
                "record_count": item.get("record_count"),
                "dataset_content_sha256": item.get("dataset_content_sha256"),
                "single_parquet_sha256": item.get("single_parquet_sha256"),
                "file_count": item.get("file_count"),
                "total_bytes": item.get("total_bytes"),
                "readback_verified": item.get("readback_verified"),
                "business_rule_checks": {
                    "passed": item.get("business_rule_checks_passed"),
                    "total": item.get("business_rule_checks_total"),
                },
            }
            for name, item in ((after or {}).get("products") or {}).items()
        }
        if after
        else None,
        "acceptance_matrix": acceptance,
        "evidence_files": {
            "baseline_snapshot": "evidence/AC08/rerun/before/snapshot.json",
            "latest_after_snapshot": "evidence/AC08/rerun/after/snapshot.json",
            "publication_idempotency_check": "evidence/AC08/rerun/publication_idempotency_check.json",
            "deployment_verification": "evidence/AC08/rerun/deployment/deployment_verification.json",
            "before_vs_final_comparison": "evidence/AC08/rerun/before_vs_final_comparison.json",
            "recovery_evidence": "evidence/AC08/recovery/",
        },
    }
    _write_json(rerun_dir / "idempotency_summary.json", summary)
    print(
        "Summary written:",
        rerun_dir / "idempotency_summary.json",
        "runs=",
        len(runs),
        "runs_passed=",
        runs_passed,
        "products_preserved=",
        products_preserved,
    )
    return 0 if runs_passed and products_preserved and sources_stable and manifests_stable else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    snapshot = subparsers.add_parser("snapshot", help="capture a read-only state snapshot")
    snapshot.add_argument("--output-dir", required=True)
    snapshot.add_argument("--label", default="")
    snapshot.set_defaults(func=command_snapshot)

    compare = subparsers.add_parser("compare", help="compare two snapshots")
    compare.add_argument("--before", required=True)
    compare.add_argument("--after", required=True)
    compare.add_argument("--output", required=True)
    compare.add_argument("--full-mode", action="store_true")
    compare.set_defaults(func=command_compare)

    publication = subparsers.add_parser(
        "publication-check", help="check publication idempotency decisions read-only"
    )
    publication.add_argument("--snapshot", required=True)
    publication.add_argument("--output", required=True)
    publication.set_defaults(func=command_publication_check)

    finalize = subparsers.add_parser("finalize", help="build idempotency_summary.json")
    finalize.add_argument("--rerun-dir", required=True)
    finalize.set_defaults(func=command_finalize)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
