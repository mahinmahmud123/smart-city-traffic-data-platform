"""Read-only access to verified SCTP artifacts for visualisation.

Sources are the local product read-back copies under
``evidence/AC07/readback_copies`` (already independently downloaded from HDFS
and verified in AC07), the machine-readable catalog and reports under
``outputs/``, and preserved evidence JSON/XML under ``evidence/``.

Every product load verifies file SHA-256 values against the published catalog,
checks the observed row count, and validates all rows against the authoritative
JSON contract before returning a DataFrame for charting. Missing or invalid
artifacts raise :class:`DashboardDataError`; the UI never substitutes synthetic
values.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from src.products.validate import load_schema, validate_rows

PRODUCT_NAMES: tuple[str, ...] = (
    "traffic_hourly_v1",
    "traffic_features_v1",
    "road_image_manifest_v1",
    "traffic_window_metrics_v1",
)

PRODUCT_SOURCES: dict[str, str] = {
    "traffic_hourly_v1": "scripts/30_run_batch.ps1",
    "traffic_features_v1": "scripts/30_run_batch.ps1",
    "road_image_manifest_v1": "scripts/70_publish_products.ps1",
    "traffic_window_metrics_v1": "scripts/60_materialize_streaming.ps1; scripts/70_publish_products.ps1",
}

REQUIRED_REPORTS: tuple[str, ...] = (
    "outputs/products/product_catalog.json",
    "outputs/products/contract_validation.json",
    "outputs/reports/spark_batch_summary.json",
    "outputs/reports/quality_report.json",
    "outputs/reports/lineage.json",
    "outputs/reports/source_inventory.json",
    "outputs/reports/sql/q1_hourly_volume_profile.csv",
    "outputs/reports/sql/q2_weekday_weekend.csv",
    "outputs/reports/sql/q3_monthly_traffic_distribution.csv",
    "outputs/reports/sql/q4_tlc_daily_trips.csv",
    "outputs/reports/sql/q5_tlc_weekday_weekend.csv",
    "outputs/streaming/streaming_evidence.json",
    "outputs/benchmarks/benchmark_report.json",
    "evidence/AC07/product_readback_verification.json",
    "evidence/AC07/kitti_limitations.json",
    "evidence/AC08/recovery/02_savepoint.txt",
    "evidence/AC08/recovery/recovery_verification.json",
    "evidence/acceptance_matrix.json",
    "evidence/_tests/unit_tests.xml",
    "evidence/_tests/integration_tests.xml",
)


class DashboardDataError(RuntimeError):
    """Raised when a required dashboard artifact is missing or invalid."""


@dataclass(frozen=True)
class ProductDataset:
    """A verified product table plus the provenance needed by the UI."""

    name: str
    frame: pd.DataFrame
    row_count: int
    source_files: tuple[str, ...]
    validation: dict[str, Any]
    integrity: dict[str, Any]
    catalog_entry: dict[str, Any]

    @property
    def passed(self) -> bool:
        return bool(self.validation.get("passed"))


def project_root(root: str | Path | None = None) -> Path:
    """Return the project root, honouring the ``SCTP_PROJECT_ROOT`` override."""
    if root is not None:
        return Path(root).resolve()
    configured = os.environ.get("SCTP_PROJECT_ROOT")
    if configured:
        return Path(configured).resolve()
    return Path(__file__).resolve().parents[3]


def rel(path: Path, root: Path) -> str:
    """Return a project-relative POSIX path string when possible."""
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _read_text(path: Path, root: Path) -> str:
    if not path.is_file():
        raise DashboardDataError(
            f"Required artifact not found: {rel(path, root)}. "
            "Run the producing pipeline stage documented in docs/DATA_PRODUCTS.md or scripts/README notes."
        )
    return path.read_text(encoding="utf-8")


def read_json_artifact(relative_path: str, root: str | Path | None = None) -> dict[str, Any]:
    """Read a JSON object artifact with an explicit error when absent/invalid."""
    base = project_root(root)
    path = (base / relative_path) if not Path(relative_path).is_absolute() else Path(relative_path)
    text = _read_text(path, base)
    try:
        document = json.loads(text)
    except json.JSONDecodeError as exc:
        raise DashboardDataError(
            f"Artifact is not valid JSON: {rel(path, base)} ({exc})"
        ) from exc
    if not isinstance(document, dict):
        raise DashboardDataError(f"Expected a JSON object in {rel(path, base)}")
    return document


def read_csv_artifact(
    relative_path: str,
    root: str | Path | None = None,
    *,
    parse_dates: list[str] | None = None,
) -> pd.DataFrame:
    """Read a CSV artifact, mapping missing/invalid files to clear errors."""
    base = project_root(root)
    path = (base / relative_path) if not Path(relative_path).is_absolute() else Path(relative_path)
    if not path.is_file():
        raise DashboardDataError(
            f"Required artifact not found: {rel(path, base)}. "
            "Run the producing pipeline stage (for example scripts/30_run_batch.ps1)."
        )
    try:
        frame = pd.read_csv(path, parse_dates=parse_dates or False)
    except pd.errors.EmptyDataError as exc:
        raise DashboardDataError(f"Artifact is empty: {rel(path, base)}") from exc
    if frame.empty:
        raise DashboardDataError(f"Artifact contains zero rows: {rel(path, base)}")
    return frame


def load_catalog(root: str | Path | None = None) -> dict[str, Any]:
    """Load and structurally validate the official product catalog."""
    catalog = read_json_artifact("outputs/products/product_catalog.json", root)
    products = catalog.get("products")
    if not isinstance(products, dict) or not products:
        raise DashboardDataError("Product catalog has no 'products' object.")
    expected = set(PRODUCT_NAMES)
    actual = set(products)
    if actual != expected:
        raise DashboardDataError(
            "Official product catalog must contain exactly the four T07 products. "
            f"Missing={sorted(expected - actual)}; unexpected={sorted(actual - expected)}."
        )
    return catalog


def catalog_product(catalog: dict[str, Any], name: str) -> dict[str, Any]:
    """Return the catalog entry for one official product."""
    entry = catalog.get("products", {}).get(name)
    if not isinstance(entry, dict):
        raise DashboardDataError(f"Product not present in catalog: {name}")
    return entry


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_product_files(
    name: str,
    catalog: dict[str, Any],
    root: str | Path | None = None,
) -> dict[str, Any]:
    """Verify local read-back copies exist and match catalog SHA-256 values."""
    base = project_root(root)
    entry = catalog_product(catalog, name)
    storage = entry.get("storage") or {}
    files = storage.get("files") or []
    if not files:
        raise DashboardDataError(f"Catalog storage file manifest is missing for {name}.")
    product_dir = base / "evidence" / "AC07" / "readback_copies" / name
    if not product_dir.is_dir():
        raise DashboardDataError(
            f"Verified local read-back copy is missing for {name}: "
            f"{rel(product_dir, base)}. Re-run scripts/70_publish_products.ps1 read-back."
        )
    checked: list[dict[str, Any]] = []
    failures: list[str] = []
    parquet_files: list[Path] = []
    for item in files:
        relative = str(item.get("relative_path", ""))
        expected = item.get("sha256")
        path = product_dir / relative
        if not path.is_file():
            failures.append(f"missing file {relative}")
            continue
        actual = _sha256_file(path)
        if expected and actual != expected:
            failures.append(f"SHA-256 mismatch for {relative}")
        checked.append({"relative_path": relative, "sha256": actual, "size_bytes": path.stat().st_size})
        if relative.endswith(".parquet"):
            parquet_files.append(path)
    if failures:
        raise DashboardDataError(
            f"Integrity check failed for {name}: {'; '.join(failures)}"
        )
    if not parquet_files:
        raise DashboardDataError(f"No Parquet data files found for {name} in {rel(product_dir, base)}.")
    return {
        "product": name,
        "source_directory": rel(product_dir, base),
        "file_count": len(checked),
        "files_verified": True,
        "files": checked,
        "parquet_files": parquet_files,
    }


def validate_frame_columns(frame: pd.DataFrame, schema_path: Path, product_name: str) -> None:
    """Fail clearly when a DataFrame lacks fields required by the contract."""
    contract = load_schema(schema_path)
    required = contract.get("required", [])
    missing = sorted(set(required) - set(frame.columns))
    if missing:
        raise DashboardDataError(
            f"{product_name} frame is missing contract-required columns: {', '.join(missing)}"
        )


def load_product_dataset(
    name: str,
    root: str | Path | None = None,
    *,
    catalog: dict[str, Any] | None = None,
    validate_limit: int | None = None,
) -> ProductDataset:
    """Load one product from verified local copies and validate its contract.

    ``validate_limit=None`` validates every row (default). Pass an integer only
    for quick smoke checks; the normal dashboard uses full validation once and
    caches the result for the server process.
    """
    if name not in PRODUCT_NAMES:
        raise DashboardDataError(
            f"Unknown official product '{name}'. Expected one of: {', '.join(PRODUCT_NAMES)}"
        )
    base = project_root(root)
    catalog_doc = catalog or load_catalog(base)
    entry = catalog_product(catalog_doc, name)
    integrity = verify_product_files(name, catalog_doc, base)

    import pyarrow as pa
    import pyarrow.parquet as pq

    tables = []
    source_files: list[str] = []
    for path in integrity["parquet_files"]:
        table = pq.read_table(path)
        tables.append(table)
        source_files.append(rel(path, base))
    combined = pa.concat_tables(tables)
    observed_rows = int(combined.num_rows)
    expected_rows = int(entry.get("record_count", -1))
    if observed_rows != expected_rows:
        raise DashboardDataError(
            f"Row-count mismatch for {name}: observed {observed_rows:,}, catalog says {expected_rows:,}."
        )

    schema_path = base / "contracts" / f"{name}.schema.json"
    if not schema_path.is_file():
        raise DashboardDataError(f"Contract schema missing: {rel(schema_path, base)}")
    contract = load_schema(schema_path)
    extra = sorted(set(combined.column_names) - set(contract.get("properties", {})))
    missing = sorted(set(contract.get("required", [])) - set(combined.column_names))
    if missing or extra:
        raise DashboardDataError(
            f"Schema mismatch for {name}: missing={missing}; unexpected={extra}."
        )

    rows = combined.to_pylist()
    result = validate_rows(rows, schema_path, limit=validate_limit)
    if not result.get("passed"):
        first = (result.get("failures") or [{}])[0]
        raise DashboardDataError(
            f"Contract validation failed for {name}: {result.get('rows_failed')} row(s); "
            f"first failure: {first}"
        )
    validation = {
        "contract": result.get("contract"),
        "contract_file": rel(schema_path, base),
        "rows_checked": result.get("rows_checked"),
        "rows_failed": result.get("rows_failed"),
        "passed": result.get("passed"),
        "full_row_validation": validation_limit_was_full(validate_limit),
        "catalog_validation": (entry.get("quality_validation") or {}).get("contract_validation"),
    }
    frame = combined.to_pandas()
    integrity_public = {key: value for key, value in integrity.items() if key != "parquet_files"}
    return ProductDataset(
        name=name,
        frame=frame,
        row_count=observed_rows,
        source_files=tuple(source_files),
        validation=validation,
        integrity=integrity_public,
        catalog_entry=entry,
    )


def validation_limit_was_full(validate_limit: int | None) -> bool:
    """Return True when the caller requested full-row contract validation."""
    return validate_limit is None


def preflight(root: str | Path | None = None) -> dict[str, Any]:
    """Check dashboard source availability without loading large frames."""
    base = project_root(root)
    missing: list[str] = []
    checks: list[dict[str, Any]] = []

    def check(relative: str, kind: str) -> None:
        path = base / relative
        exists = path.exists() if kind == "dir" else path.is_file()
        checks.append({"path": relative, "kind": kind, "exists": exists})
        if not exists:
            missing.append(relative)

    for relative in REQUIRED_REPORTS:
        check(relative, "file")
    for name in PRODUCT_NAMES:
        check(f"contracts/{name}.schema.json", "file")
        check(f"evidence/AC07/readback_copies/{name}", "dir")
    check("src/visualisation/dashboard.py", "file")
    check("docs/VISUALISATION_SOURCE_TRACE.md", "file")
    return {
        "ok": not missing,
        "project_root": str(base),
        "checks": checks,
        "missing": missing,
    }


def _main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="SCTP dashboard data preflight")
    parser.add_argument("--preflight", action="store_true", help="Check required artifacts and exit")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    args = parser.parse_args(argv)
    if not args.preflight:
        parser.print_help()
        return 0
    result = preflight()
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        if result["ok"]:
            print("Dashboard data preflight passed: all required sources are present.")
        else:
            print("Dashboard data preflight FAILED. Missing:")
            for item in result["missing"]:
                print(f"  - {item}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(_main())
