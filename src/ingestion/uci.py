"""Acquisition and profiling of the UCI Metro Interstate Traffic Volume dataset."""

from __future__ import annotations

import csv
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

from src.common.config import Config
from src.common.download import download
from src.common.logging_utils import get_logger
from src.common.manifest import atomic_write_json, file_descriptor, sha256_file, utc_now

LOGGER = get_logger(__name__)
REQUIRED_COLUMNS = (
    "holiday",
    "temp",
    "rain_1h",
    "snow_1h",
    "clouds_all",
    "weather_main",
    "weather_description",
    "date_time",
    "traffic_volume",
)


def _safe_extract_csv(archive: Path, destination: Path, force: bool) -> Path:
    """Extract the single official compressed CSV into an uncompressed file.

    The UCI archive stores ``Metro_Interstate_Traffic_Volume.csv.gz``. Nested
    paths are rejected; decompression is streamed so memory use stays bounded.
    """
    with zipfile.ZipFile(archive) as bundle:
        csv_members = [
            member
            for member in bundle.infolist()
            if member.filename.lower().endswith((".csv", ".csv.gz")) and not member.is_dir()
        ]
        if len(csv_members) != 1:
            raise ValueError(
                f"Expected exactly one CSV member in {archive.name}, "
                f"found {[m.filename for m in csv_members]}"
            )
        member = csv_members[0]
        if "/" in member.filename or "\\" in member.filename:
            raise ValueError(f"Unexpected nested member name: {member.filename}")
        if destination.is_file() and destination.stat().st_size > 0 and not force:
            return destination
        destination.parent.mkdir(parents=True, exist_ok=True)
        partial = destination.with_suffix(destination.suffix + ".part")
        with bundle.open(member) as source, partial.open("wb") as target:
            if member.filename.lower().endswith(".gz"):
                import gzip

                with gzip.GzipFile(fileobj=source) as decompressed:
                    while True:
                        block = decompressed.read(1024 * 1024)
                        if not block:
                            break
                        target.write(block)
            else:
                while True:
                    block = source.read(1024 * 1024)
                    if not block:
                        break
                    target.write(block)
        partial.replace(destination)
        return destination


def profile_csv(path: Path) -> dict[str, Any]:
    """Compute row counts, schema, coverage, and basic anomalies for the UCI CSV."""
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None:
            raise ValueError("UCI CSV has no header")
        missing = sorted(set(REQUIRED_COLUMNS) - set(reader.fieldnames))
        if missing:
            raise ValueError(f"UCI CSV is missing required columns: {missing}")
        rows = 0
        timestamps: list[str] = []
        volume_missing = 0
        negative_volume = 0
        weather_counts: Counter[str] = Counter()
        holidays: Counter[str] = Counter()
        for row in reader:
            rows += 1
            if rows % 10000 == 0:
                LOGGER.info("profiling UCI rows", extra={"extra_fields": {"rows": rows}})
            timestamps.append(row["date_time"])
            try:
                volume = int(row["traffic_volume"])
                if volume < 0:
                    negative_volume += 1
            except (TypeError, ValueError):
                volume_missing += 1
            weather_counts[row.get("weather_main") or ""] += 1
            holidays[row.get("holiday") or ""] += 1

    duplicate_count = len(timestamps) - len(set(timestamps))
    return {
        "row_count": rows,
        "column_count": len(REQUIRED_COLUMNS),
        "columns": list(REQUIRED_COLUMNS),
        "first_timestamp_local": min(timestamps),
        "last_timestamp_local": max(timestamps),
        "distinct_timestamps": len(set(timestamps)),
        "duplicate_timestamps": duplicate_count,
        "missing_traffic_volume": volume_missing,
        "negative_traffic_volume": negative_volume,
        "weather_main_distribution": dict(weather_counts.most_common()),
        "holiday_value_counts": dict(holidays.most_common(10)),
        "timezone_interpretation": (
            "Local CST per UCI documentation; this project applies a fixed UTC-06:00 "
            "interpretation and retains the original timestamp text."
        ),
    }


def acquire(config: Config, *, force: bool = False) -> dict[str, Any]:
    """Download, preserve, and profile the official UCI archive.

    The original ZIP and decompressed CSV are retained. Re-running the function
    reuses valid files unless ``force`` is true.
    """
    raw_dir = config.path("paths.raw") / "uci"
    manifest_dir = config.path("paths.manifests")
    usage = config.require("sources.uci")

    archive = raw_dir / "metro_interstate_traffic_volume.zip"
    csv_path = raw_dir / "Metro_Interstate_Traffic_Volume.csv"
    download_meta = download(usage["download_url"], archive, force=force)
    _safe_extract_csv(archive, csv_path, force=force)
    profile = profile_csv(csv_path)

    manifest = {
        "source_id": usage["source_id"],
        "source_name": "UCI Metro Interstate Traffic Volume",
        "official_page": usage["official_page"],
        "download_url": usage["download_url"],
        "license": usage["license"],
        "citation": usage["citation"],
        "retrieved_at_utc": download_meta["retrieved_at_utc"],
        "acquisition_status": "success",
        "acquisition_pattern": "file-based batch download (ZIP containing one CSV)",
        "files": [
            file_descriptor(archive, label="official_archive"),
            file_descriptor(csv_path, label="decompressed_source"),
        ],
        "row_count": profile["row_count"],
        "distinct_business_keys": profile["distinct_timestamps"],
        "business_key": "date_time (one documented road segment and westbound direction)",
        "schema": profile["columns"],
        "coverage": {
            "first_timestamp_local": profile["first_timestamp_local"],
            "last_timestamp_local": profile["last_timestamp_local"],
            "timezone": profile["timezone_interpretation"],
            "spatial": "I-94 westbound, ATR station 301 between Minneapolis and St Paul, Minnesota",
        },
        "profile": {
            "duplicate_timestamps": profile["duplicate_timestamps"],
            "missing_traffic_volume": profile["missing_traffic_volume"],
            "negative_traffic_volume": profile["negative_traffic_volume"],
            "weather_main_distribution": profile["weather_main_distribution"],
            "holiday_value_counts": profile["holiday_value_counts"],
        },
        "known_limitations": [
            "One road segment and direction only; not a city-wide network.",
            "CST handling is a documented fixed-offset interpretation, not a full tz database reconstruction.",
            "Bundled weather columns are part of the UCI file and are not an independent API ingestion.",
        ],
        "profile_sha256": sha256_file(csv_path),
        "profiled_at_utc": utc_now(),
    }
    manifest_path = manifest_dir / "uci_metro_traffic.manifest.json"
    atomic_write_json(manifest_path, manifest)
    LOGGER.info(
        "UCI acquisition complete",
        extra={"extra_fields": {"rows": profile["row_count"], "manifest": str(manifest_path)}},
    )
    return manifest
