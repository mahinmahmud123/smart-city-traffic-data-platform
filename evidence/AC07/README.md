# AC07 / T07 — Four consumable data products (COMPLETED, verified)

Status: **verified** — 4/4 official products are published under HDFS
`/gold/products/`, contract-validated over every read-back row, and
independently read back from fresh HDFS downloads with PyArrow. `tlc_daily_zone_v1`
is kept as an additional analytical dataset, never counted as a T07 product.

Final publication run ID: `publish-20261216T035224Z-6c6802dc` (idempotent rerun;
the new products were first created by `publish-20261216T034031Z-14c72d0d`).

## What to open first

| File | Shows |
|---|---|
| `product_readback_verification.json` | Independent fresh-HDFS-download + PyArrow read-back of all four products (`all_passed=true`, `passed_count=4`) with actual file bytes, SHA-256, schema, counts, contract validation, business-rule checks, observed metrics |
| `product_catalog.json` | Machine-readable catalogue of the four official products plus separate `additional_datasets.tlc_daily_zone_v1`; copy also at `outputs/products/product_catalog.json` and HDFS `/gold/products/_catalog/` |
| `contract_validation.json` | Full-row JSON-contract validation (`limit=None`, 0 failed rows) for all four read-back products |
| `counts.json` | Compact observed record/file/byte/object/sum counts derived from `product_readback_verification.json` |
| `reports/<product>_report.json` | Per-product metadata + independent read-back report |
| `metadata/<product>.json` | Per-product metadata formalized from read-back evidence |
| `schemas/<product>.schema.json` | Contract schema used for each product (copies of `contracts/*.schema.json`) |
| `checksums.json` | Per-file size/SHA-256, dataset fingerprint, and streaming staging-source preservation proof |
| `baseline_preservation.json` | Proof that existing batch products, `tlc_daily_zone_v1`, and streaming staging were unchanged from `hdfs_baseline_manifest.json` |
| `lineage.json` | Source provenance and lineage edges for all four products |
| `kitti_limitations.json` | KITTI metadata-only acquisition status and why the product is contract-compliant, not blocked |
| `readback_copies/<product>/` | Exact files downloaded fresh from HDFS during the final run; tests read these actual Parquet bytes |
| `publication_log.jsonl` | Machine-readable publication / idempotency / read-back event log |
| `publish.log`, `publish_cli_output.log` | Final-run logging output |
| `hdfs_gold_products_listing.txt`, `hdfs_gold_products_fsck.txt` | Final `hdfs dfs -ls -R /gold/products` (includes `_catalog`) and HEALTHY `hdfs fsck /gold/products` |
| `hdfs_catalog_listing.txt`, `hdfs_staging_listing.txt` | HDFS catalogue and preserved streaming staging listings |
| `hdfs_baseline_manifest.json`, `environment_before.txt`, `environment_after.txt` | Pre-publication baseline/resource snapshot and post-publication environment check |
| `../../docs/DATA_PRODUCT_CATALOGUE.md`, `../../docs/DATA_PRODUCTS.md` | Generated human-readable catalogue and consumer guide |

## The four official products (all verified from HDFS bytes)

| Product | Engine | Grain / business key | Rows | HDFS bytes | Recorded SHA-256 | Business checks |
|---|---|---|---:|---:|---|---:|
| `traffic_hourly_v1` | PySpark batch (Data files preserved untouched) | road × UTC hour / `(road_id, window_start_utc)` | 40,565 | 389,879 parquet + `_SUCCESS` | parquet `e58a06f40dfa87bcb70ec1d66626d94bbeb53f2af609408605262912903f622d`; dataset `58b7cabc009a45bd42605ad856fd8c254e73714658e5c3b7aec41ed45c881748` | 15/15 |
| `traffic_features_v1` | PySpark batch (Data files preserved untouched) | road × UTC hour / `(road_id, window_start_utc)` | 40,565 | 485,514 across 3 files | dataset fingerprint `45bbdf3d0bfdb31289cfbea604b158da7607c930810b172f6f8b04c8cf556e61` | 19/19 |
| `road_image_manifest_v1` | PyArrow (typed metadata-only manifest) | KITTI image id / `(image_id)` | 7,481 | 669,101 parquet + `_SUCCESS` | parquet `ed4631ec820b70294736d2c74712f289b644ca82aacd97b79ea892f1724d2e61`; dataset `793cd6fa8fc32e9fb1c3ed90e9de66afeb9aac21911bef176545494fd63969e7` | 23/23 |
| `traffic_window_metrics_v1` | Byte-for-byte publication of verified T04 staging parquet | road × 5-minute event-time window / `(road_id, window_start_utc)` | 13,000 | 208,211 parquet + `_SUCCESS` | parquet `b94a30c8b280b5e2031f88a37b44d4a761d89470e6c85fe7f2aa5810994594bb`; dataset `c5e8855633dee53fab46d2580338c8371edf1539002eba124af6859a67ede44b` | 24/24 |

Every product metadata record includes version, schema/types, units, granularity,
business key, source provenance, creation timestamp, record count, storage
location, SHA-256, quality validation status, known limitations, and consumer
read instructions.

## Product-specific proof highlights

- **`traffic_hourly_v1`**: 40,565 unique `(road_id, window_start_utc)` keys;
  road `I94-WB`; `traffic_unit=vehicles_per_hour`; `average_speed_kmh` is null
  for every row (source has no speed); `observation_count >= 1`;
  `product_version=1.0.0`; matches the Spark batch summary counts and baseline
  file hash.
- **`traffic_features_v1`**: 40,565 unique keys; 32,128 `train` + 8,437 `test`
  chronological split rows; `lag_1_hour_volume` only from the immediately
  preceding UTC hour or null (availability flag aligned); calendar fields,
  category thresholds, and target values match `traffic_hourly_v1` row by row;
  target definition and non-leaking prediction time verified; cutoff recorded as
  `2017-10-13T14:00:00+00:00`.
- **`road_image_manifest_v1`**: 7,481 rows with contiguous unique ids
  `000000..007480`; all `image_available=false`, null `file_size_bytes`/`sha256`;
  `label_available=true`; every `label_sha256`, `object_count`, and
  `object_classes` verified against the 7,481 acquired `data/raw/kitti/label_2`
  label files; 0 missing labels, 0 mismatches; 51,865 total objects; 0 image
  pixels present or downloaded. This metadata-only manifest is permitted by the
  official specification §7 and contract, so AC07 is **not blocked**.
- **`traffic_window_metrics_v1`**: 13,000 rows, 13,000 unique keys; sum
  `event_count=13,000`; sum `traffic_count_total=42,529,890`; window-start range
  `2012-10-02T15:00:00Z`..`2014-06-08T03:00:00Z`; road `I94-WB`; 5-minute
  window ends; `late_event_count` null by contract;
  `delivery_guarantee=at_least_once_kafka_sink` (at-least-once, never
  exactly-once); one accepted open-tail event at `2014-06-08T04:00:00Z` is
  intentionally absent; published parquet bytes equal the preserved HDFS
  staging file `b94a30c8...4594bb` before and after publication; streaming was
  not rerun.

## Idempotency, preservation, and safe replacement

- The two existing Spark batch products were **not rewritten**; a fresh HDFS
  snapshot at the end of the run matches `hdfs_baseline_manifest.json` file for
  file (hourly dataset `58b7cabc...`; features dataset `45bbdf3d...`).
- `tlc_daily_zone_v1` also remained byte-identical (32 files) and is listed only
  under `additional_datasets`.
- The initial publication run created the two new HDFS product directories
  atomically (staged under `/gold/products/_staging/` then HDFS `-mv`), then
  stopped before verification because of a publisher bug
  (`kitti_manifest_json` passed as parsed dict instead of path); the bug was
  fixed without touching the published bytes.
- Two subsequent runs found existing identical product directories and recorded
  `unchanged_existing_identical` for both new products — **no overwrite** and no
  `_archive/` directory was created. A differing existing product is refused by
  default (`PublicationConflictError`); explicit `--replace-existing` archives
  the old product under `/gold/products/_archive/<product>/<UTC-timestamp>_<id>/`
  before atomic placement.
- The streaming staging file at
  `/gold/staging/streaming/traffic_window_metrics_v1/traffic_window_metrics_v1.parquet`
  is still present, 208,211 bytes, SHA-256
  `b94a30c8b280b5e2031f88a37b44d4a761d89470e6c85fe7f2aa5810994594bb`.
- `hdfs fsck /gold/products` final status: **HEALTHY**, 3 DataNodes, 48 files,
  43 blocks, average replication 3.0, 0 missing/corrupt blocks.

## Tests and acceptance

- Unit tests: **68 passed** (`evidence/_tests/unit_tests.xml`), including
  `tests/unit/test_product_publication.py` (idempotency/no-overwrite decisions,
  typed KITTI manifest builder, RFC 3339 date-time validation).
- Integration tests: **31 passed, 0 skipped**
  (`evidence/_tests/integration_tests.xml`), including
  `tests/integration/test_published_products.py` which reads the actual
  HDFS-read-back Parquet copies and verifies contracts, counts, keys, required
  fields, lineage, checksums, catalogue completeness, preservation, repeated
  publication log, HDFS listing/fsck, docs, and acceptance status.
- `python -m src.quality.acceptance`: **7 verified (AC01–AC07), 2 partial
  (AC08, AC09), 0 pending**; AC07 is `verified` and its check requires the
  actual independent HDFS read-back evidence, not only the local catalogue.

## Resources and scope discipline

- Host free RAM before/after stayed below 1.5 GiB (~0.8–0.9 GiB free of
  7.92 GiB), so **no Spark, Kafka, or Flink service was started**; publishing
  used lightweight HDFS CLI operations and host Python/PyArrow only.
- Disk free remained well above 8 GiB (18.35 GiB at final snapshot).
- Only NameNode + 3 DataNodes remained running; all 7 named volumes were
  preserved; no prune, `down -v`, or volume removal was performed.
- No KITTI images were downloaded; no dashboard/AC08 rerun was executed; no
  commit/push was made.

## Reproduce

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/70_publish_products.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/80_run_tests.ps1
.venv\Scripts\python.exe -m src.quality.acceptance
```

`scripts/70_publish_products.ps1` refuses to run below 8 GiB free disk, invokes
the publisher, captures `evidence/AC07/publish_cli_output.log`, copies
`outputs/logs/publish.log`, and exits non-zero if any of the four products fails
contract or read-back verification.
