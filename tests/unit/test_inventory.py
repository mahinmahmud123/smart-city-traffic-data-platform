"""Regression tests for the cross-source inventory builder."""

from __future__ import annotations

import json
from pathlib import Path

from src.ingestion.run_ingestion import build_inventory, merge_manifests


def manifest(source_id: str, row_count: int) -> dict:
    """Return a minimal manifest shaped like the real acquisition output."""
    return {
        "source_id": source_id,
        "source_name": source_id,
        "acquisition_status": "success",
        "row_count": row_count,
        "schema": [{"name": "a"}],
        "known_limitations": [],
    }


def test_merge_keeps_sources_from_earlier_runs() -> None:
    existing = [manifest("uci_metro_traffic", 48204), manifest("open_meteo_archive", 52560)]
    fresh = [manifest("nyc_tlc_trips", 2964624)]

    merged = merge_manifests(existing, fresh)

    assert [item["source_id"] for item in merged] == [
        "uci_metro_traffic",
        "open_meteo_archive",
        "nyc_tlc_trips",
    ]


def test_merge_prefers_the_fresh_manifest() -> None:
    existing = [manifest("nyc_tlc_trips", 1)]
    fresh = [manifest("nyc_tlc_trips", 2964624)]

    merged = merge_manifests(existing, fresh)

    assert len(merged) == 1
    assert merged[0]["row_count"] == 2964624


def test_build_inventory_writes_all_sources(tmp_path: Path) -> None:
    target = tmp_path / "source_inventory.json"
    inventory = build_inventory(
        [manifest("uci_metro_traffic", 48204), manifest("nyc_tlc_trips", 2964624)],
        target,
    )

    assert inventory["source_count"] == 2
    on_disk = json.loads(target.read_text(encoding="utf-8"))
    assert on_disk["source_count"] == 2
    assert {item["source_id"] for item in on_disk["sources"]} == {
        "uci_metro_traffic",
        "nyc_tlc_trips",
    }
