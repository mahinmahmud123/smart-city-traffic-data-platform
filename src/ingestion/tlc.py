"""Acquisition and metadata profiling of NYC TLC yellow taxi trip records."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pyarrow.compute as pc
import pyarrow.parquet as pq

from src.common.config import Config
from src.common.download import download
from src.common.logging_utils import get_logger
from src.common.manifest import atomic_write_json, file_descriptor, utc_now

LOGGER = get_logger(__name__)


def _iso(value: Any) -> str | None:
    """Convert a pyarrow scalar timestamp to ISO text when present."""
    if value is None:
        return None
    try:
        return value.isoformat()
    except AttributeError:
        return str(value)


def _profile_parquet(path: Path, time_column: str) -> dict[str, Any]:
    """Read Parquet metadata and the pickup-time column for coverage statistics."""
    parquet = pq.ParquetFile(path)
    schema = parquet.schema_arrow
    if time_column not in schema.names:
        raise ValueError(f"TLC file is missing expected time column: {time_column}")
    column = pq.read_table(path, columns=[time_column]).column(time_column)
    minimum = pc.min(column).as_py()
    maximum = pc.max(column).as_py()
    null_count = column.null_count
    # Free the column reference before the next stage.
    del column
    sample = parquet.read_row_group(0).slice(0, 5).to_pylist()
    return {
        "row_count": parquet.metadata.num_rows,
        "row_group_count": parquet.metadata.num_row_groups,
        "column_count": len(schema.names),
        "schema": [{"name": field.name, "type": str(field.type)} for field in schema],
        "coverage": {
            "time_column": time_column,
            "min_timestamp": _iso(minimum),
            "max_timestamp": _iso(maximum),
            "null_time_values": null_count,
            "spatial": "NYC taxi zones (PULocationID / DOLocationID)",
        },
        "sample_rows": sample,
    }


def acquire(config: Config, *, force: bool = False) -> dict[str, Any]:
    """Download the selected official TLC month and profile its Parquet schema.

    The taxi-trip dataset is kept semantically separate from the I-94 sensor
    counts. Distinct business-key accounting is performed by the distributed
    Spark job because it requires a shuffle over ~3 million records.
    """
    usage = config.require("sources.tlc")
    raw_dir = config.path("paths.raw") / "tlc"
    manifest_dir = config.path("paths.manifests")
    destination = raw_dir / f"yellow_tripdata_{usage['period']}.parquet"

    download_meta = download(usage["download_url"], destination, force=force)
    profile = _profile_parquet(destination, "tpep_pickup_datetime")

    manifest = {
        "source_id": usage["source_id"],
        "source_name": "NYC TLC Yellow Taxi Trip Records",
        "official_page": usage["official_page"],
        "download_url": usage["download_url"],
        "period": usage["period"],
        "license": usage["license"],
        "retrieved_at_utc": download_meta["retrieved_at_utc"],
        "acquisition_status": "success",
        "acquisition_pattern": "file-based Parquet batch download",
        "file": file_descriptor(destination, label="official_monthly_parquet"),
        "row_count": profile["row_count"],
        "row_group_count": profile["row_group_count"],
        "column_count": profile["column_count"],
        "schema": profile["schema"],
        "coverage": profile["coverage"],
        "sample_rows": profile["sample_rows"],
        "business_key": usage["business_key"],
        "distinct_business_records": None,
        "distinct_business_records_status": (
            "Deferred to the Spark batch verification; see outputs/reports/source_counts.json."
        ),
        "data_semantics": (
            "One row is one completed taxi trip. This is urban taxi mobility, not a "
            "road-sensor vehicle count; it must not be joined to I-94 volumes as if equivalent."
        ),
        "known_limitations": [
            "TLC states that trip data are supplied by technology providers and are not guaranteed accurate.",
            "Location IDs reference the TLC taxi zone lookup, not the I-94 corridor.",
            "The file is a single month (not a complete year).",
        ],
        "profiled_at_utc": utc_now(),
    }
    manifest_path = manifest_dir / "nyc_tlc_trips.manifest.json"
    atomic_write_json(manifest_path, manifest)
    LOGGER.info(
        "TLC acquisition complete",
        extra={"extra_fields": {"rows": profile["row_count"], "manifest": str(manifest_path)}},
    )
    return manifest
