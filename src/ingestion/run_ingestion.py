"""Acquire all four real sources and build the source inventory."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Callable

from src.common.config import load_config
from src.common.logging_utils import configure_logging, get_logger
from src.common.manifest import atomic_write_json, utc_now
from src.ingestion import kitti, open_meteo, tlc, uci

LOGGER = get_logger(__name__)
ACQUIRERS: dict[str, Callable] = {
    "uci": uci.acquire,
    "open_meteo": open_meteo.acquire,
    "tlc": tlc.acquire,
    "kitti": kitti.acquire,
}


def load_existing_manifests(manifest_dir: Path) -> list[dict]:
    """Load every per-source manifest already on disk.

    Running a subset of sources must not shrink the cross-source inventory, so
    previously acquired manifests are merged with the results of this run.
    """
    manifests: list[dict] = []
    for path in sorted(manifest_dir.glob("*.manifest.json")):
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            LOGGER.warning("ignoring unreadable manifest", extra={"extra_fields": {"path": str(path)}})
            continue
        if isinstance(document, dict) and document.get("source_id"):
            manifests.append(document)
    return manifests


def merge_manifests(existing: list[dict], fresh: list[dict]) -> list[dict]:
    """Return manifests keyed by source id, with fresh results taking priority."""
    merged = {manifest["source_id"]: manifest for manifest in existing}
    for manifest in fresh:
        merged[manifest["source_id"]] = manifest
    order = ["uci_metro_traffic", "open_meteo_archive", "nyc_tlc_trips", "kitti_object_detection"]
    return sorted(
        merged.values(),
        key=lambda manifest: (
            order.index(manifest["source_id"]) if manifest["source_id"] in order else len(order),
            manifest["source_id"],
        ),
    )


def build_inventory(manifests: list[dict], inventory_path: Path) -> dict:
    """Create a compact cross-source inventory from individual manifests."""
    sources = []
    for manifest in manifests:
        sources.append(
            {
                "source_id": manifest["source_id"],
                "source_name": manifest.get("source_name"),
                "official_page": manifest.get("official_page"),
                "acquisition_pattern": manifest.get("acquisition_pattern"),
                "acquisition_status": manifest.get("acquisition_status"),
                "license": manifest.get("license"),
                "retrieved_at_utc": manifest.get("retrieved_at_utc"),
                "row_count": manifest.get("row_count", manifest.get("label_file_count")),
                "distinct_business_records": manifest.get("distinct_business_records"),
                "schema_field_count": len(manifest.get("schema", [])),
                "coverage": manifest.get("coverage"),
                "known_limitations": manifest.get("known_limitations", []),
            }
        )
    inventory = {
        "inventory_version": "1.0.0",
        "generated_at_utc": utc_now(),
        "source_count": len(sources),
        "sources": sources,
        "notes": [
            "Counts are reported per source and are never summed across incompatible grains.",
            "Taxi trips are not road-sensor counts; KITTI labels are not images.",
        ],
    }
    atomic_write_json(inventory_path, inventory)
    return inventory


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for repeatable multi-source acquisition."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sources",
        default="uci,open_meteo,tlc,kitti",
        help="Comma-separated subset of uci,open_meteo,tlc,kitti",
    )
    parser.add_argument("--force", action="store_true", help="Re-download even when files exist")
    parser.add_argument(
        "--inventory-only",
        action="store_true",
        help="Rebuild the cross-source inventory from manifests without downloading",
    )
    args = parser.parse_args(argv)

    config = load_config()
    log_dir = config.path("paths.logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    configure_logging(log_file=log_dir / "ingestion.log")

    selected = [name.strip() for name in args.sources.split(",") if name.strip()]
    unknown = sorted(set(selected) - set(ACQUIRERS))
    if unknown:
        parser.error(f"Unknown sources: {unknown}")

    results = []
    failures = 0
    manifest_dir = config.path("paths.manifests")
    manifest_dir.mkdir(parents=True, exist_ok=True)

    if args.inventory_only:
        inventory = build_inventory(load_existing_manifests(manifest_dir), manifest_dir / "source_inventory.json")
        atomic_write_json(config.path("paths.reports") / "source_inventory.json", inventory)
        print(f"Inventory rebuilt from {inventory['source_count']} manifest(s): {manifest_dir / 'source_inventory.json'}")
        return 0

    for name in selected:
        LOGGER.info("starting source acquisition", extra={"extra_fields": {"source": name}})
        try:
            manifest = ACQUIRERS[name](config, force=args.force)
            results.append(manifest)
        except Exception as error:  # noqa: BLE001 - one source must not hide the others
            failures += 1
            LOGGER.exception(
                "source acquisition failed",
                extra={"extra_fields": {"source": name, "error": str(error)}},
            )

    inventory = build_inventory(
        merge_manifests(load_existing_manifests(manifest_dir), results),
        manifest_dir / "source_inventory.json",
    )
    reports = config.path("paths.reports")
    atomic_write_json(reports / "source_inventory.json", inventory)
    print(
        f"Acquired {len(results)} source(s), {failures} failure(s). "
        f"Inventory: {manifest_dir / 'source_inventory.json'}"
    )
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
