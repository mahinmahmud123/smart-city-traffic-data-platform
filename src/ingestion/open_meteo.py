"""Independent API ingestion of Open-Meteo historical reanalysis weather."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from src.common.config import Config
from src.common.io_utils import ensure_free_space
from src.common.logging_utils import get_logger
from src.common.manifest import atomic_write_json, file_descriptor, sha256_bytes, sha256_file, utc_now

LOGGER = get_logger(__name__)


def _fetch(url: str, timeout: int = 120) -> tuple[bytes, dict[str, str]]:
    """Fetch an API response with an explicit project user agent."""
    request = Request(
        url,
        headers={
            "User-Agent": "SCTP-Student-Project/1.0 (university coursework)",
            "Accept": "application/json",
        },
    )
    with urlopen(request, timeout=timeout) as response:  # nosec: fixed official HTTPS endpoint
        return response.read(), {key.lower(): value for key, value in response.headers.items()}


def _write_csv(document: dict[str, Any], path: Path) -> int:
    """Normalize the wide JSON hourly arrays into a long, analysis-ready CSV."""
    hourly = document.get("hourly")
    if not isinstance(hourly, dict) or "time" not in hourly:
        raise ValueError("Open-Meteo response does not contain an hourly time series")
    times = hourly["time"]
    variables = [name for name in hourly if name != "time"]
    lengths = {len(hourly[name]) for name in variables} | {len(times)}
    if len(lengths) != 1:
        raise ValueError(f"Open-Meteo hourly arrays have inconsistent lengths: {sorted(lengths)}")

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["time_local", *variables])
        for index, timestamp in enumerate(times):
            writer.writerow([timestamp, *(hourly[name][index] for name in variables)])
    return len(times)


def acquire(config: Config, *, force: bool = False) -> dict[str, Any]:
    """Request the configured historical period and preserve request provenance.

    Open-Meteo historical data are reanalysis products, not an instrument at the
    UCI traffic sensor. The project therefore profiles this source separately and
    does not fabricate a traffic-weather join.
    """
    usage = config.require("sources.open_meteo")
    raw_dir = config.path("paths.raw") / "open_meteo"
    manifest_dir = config.path("paths.manifests")
    response_path = raw_dir / "open_meteo_response.json"
    csv_path = raw_dir / "open_meteo_hourly.csv"
    manifest_path = manifest_dir / "open_meteo_archive.manifest.json"

    query = {
        "latitude": usage["latitude"],
        "longitude": usage["longitude"],
        "start_date": usage["start_date"],
        "end_date": usage["end_date"],
        "hourly": ",".join(usage["hourly"]),
        "timezone": usage["timezone"],
    }
    url = f"{usage['endpoint']}?{urlencode(query)}"

    if response_path.is_file() and not force:
        payload = response_path.read_bytes()
        headers: dict[str, str] = {}
        status = "reused"
    else:
        ensure_free_space(raw_dir, 50 * 1024**2)
        payload, headers = _fetch(url)
        raw_dir.mkdir(parents=True, exist_ok=True)
        temporary = response_path.with_suffix(".json.part")
        temporary.write_bytes(payload)
        temporary.replace(response_path)
        status = "downloaded"

    document = json.loads(payload)
    row_count = _write_csv(document, csv_path)
    returned_units = document.get("hourly_units", {})

    manifest = {
        "source_id": usage["source_id"],
        "source_name": "Open-Meteo Historical Weather API",
        "official_page": usage["official_page"],
        "endpoint": usage["endpoint"],
        "request_url": url,
        "request_parameters": query,
        "retrieved_at_utc": utc_now(),
        "acquisition_status": "success",
        "acquisition_pattern": "independent HTTP API request (JSON, reanalysis archive)",
        "response_status": status,
        "acquisition_start_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "latitude_requested": usage["latitude"],
        "longitude_requested": usage["longitude"],
        "latitude_returned": document.get("latitude"),
        "longitude_returned": document.get("longitude"),
        "elevation_m": document.get("elevation"),
        "timezone_returned": document.get("timezone"),
        "utc_offset_seconds": document.get("utc_offset_seconds"),
        "generation_time_ms": document.get("generationtime_ms"),
        "hourly_variables": usage["hourly"],
        "hourly_units": returned_units,
        "row_count": row_count,
        "files": [
            {"file_name": response_path.name, "file_size_bytes": response_path.stat().st_size,
             "sha256": sha256_bytes(payload), "label": "raw_api_response"},
            file_descriptor(csv_path, label="normalized_hourly_csv"),
        ],
        "http_headers": headers,
        "schema": ["time_local", *usage["hourly"]],
        "coverage": {
            "first_timestamp_local": document["hourly"]["time"][0],
            "last_timestamp_local": document["hourly"]["time"][-1],
            "timezone": document.get("timezone"),
            "spatial_resolution_note": "Reanalysis grid point nearest the requested coordinate.",
        },
        "data_semantics": (
            "Historical reanalysis weather, not a direct observation at the I-94 traffic "
            "sensor; no traffic-weather join is published as a factual alignment."
        ),
        "license": usage["license"],
        "known_limitations": [
            "Model/grid resolution changes over time and is not a station measurement.",
            "Requested coordinates are a reference point, not the sensor location.",
            "API terms must be rechecked before redistribution.",
        ],
        "response_sha256": sha256_bytes(payload),
        "csv_sha256": sha256_file(csv_path),
        "profiled_at_utc": utc_now(),
    }
    atomic_write_json(manifest_path, manifest)
    LOGGER.info(
        "Open-Meteo acquisition complete",
        extra={"extra_fields": {"rows": row_count, "manifest": str(manifest_path)}},
    )
    return manifest
