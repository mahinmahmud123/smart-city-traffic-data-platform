# AC01 - Repeatable multi-source ingestion

## What to open

| File | Shows |
|---|---|
| `acquisition.log` | Full run of `scripts/10_acquire_data.ps1`: 4 sources, 0 failures, row counts |
| `source_inventory.json` | Four sources, acquisition pattern, status, counts |
| `uci_metro_traffic.manifest.json` | Official ZIP/CSV hashes, schema, coverage, limitations |
| `open_meteo_archive.manifest.json` | Exact request URL, response hash, returned units/timezone |
| `nyc_tlc_trips.manifest.json` | Official Parquet size/hash, schema, coverage |
| `kitti_object_detection.manifest.json` | Label count, class distribution, image_available=false |

Also see `outputs/logs/ingestion.log` for structured JSON log lines.

## Measured counts (2026-12-15)

| Source | Records |
|---|---|
| UCI Metro Interstate Traffic | 48,204 |
| Open-Meteo archive (Minneapolis) | 52,560 |
| NYC TLC yellow taxi 2024-01 | 2,964,624 |
| KITTI object labels | 7,481 label files (metadata only) |

## What proves repeatability

- Re-running `scripts/10_acquire_data.ps1` reuses valid files and recomputes
  hashes; it does not append or mutate source files.
- Downloads write to `.part` then atomically replace.
- Every download checks for 8 GiB free disk before writing.
- The cross-source inventory merges every existing manifest, so re-running a
  subset of sources cannot shrink it (regression test
  `tests/unit/test_inventory.py`).

## Known limitation

KITTI image pixels require registration and ~12 GB; only official labels and the
devkit are acquired. This is recorded, not hidden.
