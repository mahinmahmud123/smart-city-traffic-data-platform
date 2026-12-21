# Data Products (T07 / AC07)

This document is generated from the verified machine catalogue
`outputs/products/product_catalog.json` (copy: `evidence/AC07/product_catalog.json`)
and the independent HDFS read-back verification
`evidence/AC07/product_readback_verification.json`.

## Official T07 product set

Exactly four mandatory Gold products are assessed for T07 / AC07:

1. `traffic_hourly_v1` - Spark Gold road-hour traffic volume.
2. `traffic_features_v1` - Spark Gold time-safe features and chronological split.
3. `road_image_manifest_v1` - metadata-only KITTI inventory (no image pixels).
4. `traffic_window_metrics_v1` - PyFlink five-minute streaming window metrics.

`tlc_daily_zone_v1` is retained under `/gold/products/tlc_daily_zone_v1` as an
additional analytical output from T03 and is catalogued separately below; it is
never a substitute for any of the four mandatory products.

## Machine-readable catalogue and contracts

| Artifact | Location |
|---|---|
| Machine catalogue | `outputs/products/product_catalog.json`, `evidence/AC07/product_catalog.json`, HDFS `/gold/products/_catalog/product_catalog.json` |
| Per-product metadata | `outputs/products/metadata/<product>.json`, `evidence/AC07/metadata/`, HDFS `/gold/products/_catalog/<product>.json` |
| Contract validation | `outputs/products/contract_validation.json`, `evidence/AC07/contract_validation.json` |
| Independent read-back | `evidence/AC07/product_readback_verification.json`, `evidence/AC07/reports/<product>_report.json` |
| JSON contracts | `contracts/{traffic_hourly_v1,traffic_features_v1,road_image_manifest_v1,traffic_window_metrics_v1}.schema.json` |
| Human catalogue | `docs/DATA_PRODUCT_CATALOGUE.md` |

## Product summary

| Product | Version | Records | Grain | Business key | HDFS path | SHA-256 | Validation |
|---|---|---:|---|---|---|---|---|
| `traffic_hourly_v1` | `1.0.0` | 40,565 | one row per road_id and UTC hour (direction partition westbound) | `road_id, window_start_utc` | `/gold/products/traffic_hourly_v1` | `e58a06f40dfa87bcb70ec1d66626d94bbeb53f2af609408605262912903f622d` | passed |
| `traffic_features_v1` | `1.0.0` | 40,565 | one row per road_id and UTC hour (feature row; temporal_split partition train/test) | `road_id, window_start_utc` | `/gold/products/traffic_features_v1` | `45bbdf3d0bfdb31289cfbea604b158da7607c930810b172f6f8b04c8cf556e61` | passed |
| `road_image_manifest_v1` | `1.0.0` | 7,481 | one row per KITTI training image id (metadata-only manifest; no image pixels) | `image_id` | `/gold/products/road_image_manifest_v1` | `ed4631ec820b70294736d2c74712f289b644ca82aacd97b79ea892f1724d2e61` | passed |
| `traffic_window_metrics_v1` | `1.0.0` | 13,000 | one row per road_id and five-minute event-time window | `road_id, window_start_utc` | `/gold/products/traffic_window_metrics_v1` | `b94a30c8b280b5e2031f88a37b44d4a761d89470e6c85fe7f2aa5810994594bb` | passed |

## How to consume a product

All four products are Apache Parquet (Snappy) under HDFS `/gold/products/`.
Consumers can read them with PyArrow after either:

1. Reading the HDFS URI (`hdfs://namenode:9000/gold/products/<product>`) from an
   environment with Hadoop filesystem support; or
2. Downloading the product directory through the running NameNode container:

```powershell
docker exec sctp-student-namenode-1 hdfs dfs -get /gold/products/<product> /tmp/<product>
docker cp sctp-student-namenode-1:/tmp/<product> ./<product>
.venv/Scripts/python.exe -c "import pyarrow.parquet as pq; t = pq.read_table('./<product>'); print(t.schema); print(t.num_rows)"
```

Read all Parquet parts as one dataset; row order is not part of the contract.
Validate rows against `contracts/<product>.schema.json` and use the listed
business key for joins and uniqueness.

## Per-product semantics and limitations

### `traffic_hourly_v1`

- Status: **published_and_verified** (contract rows checked: 40,565; failed: 0; business checks: 15/15).
- Engine: PySpark batch (Spark 4.3.0). Layer: Gold. Version: `1.0.0`.
- Storage: `hdfs://namenode:9000/gold/products/traffic_hourly_v1`; 389,879 bytes; 2 files; SHA-256 `e58a06f40dfa87bcb70ec1d66626d94bbeb53f2af609408605262912903f622d`.
- Business key: `road_id, window_start_utc`.
- Units: `traffic_volume_total` = vehicles per hour (sum of accepted UCI observations in that hour); `observation_count` = count of accepted UCI observations contributing to the hour; `average_speed_kmh` = km/h (null in every row; source has no speed); `window_start_utc` = UTC hour start.
- Source: `uci_metro_traffic`; provenance details are in the catalogue and per-product metadata JSON.

Known limitations:

- Covers one westbound I-94 segment (I94-WB) in Minnesota; not a city-wide road network.
- average_speed_kmh is null for every row because the UCI source does not publish speed.
- Local source timestamps are interpreted as fixed UTC-06:00 (CST) without daylight-saving adjustment; this interpretation is recorded in source_timezone.
- Traffic volume is not joined to weather in this product; the UCI road and Open-Meteo grid point are different observation semantics.

Consumer notes:

- Product version: 1.0.0; contract: contracts/traffic_hourly_v1.schema.json.
- Read all Parquet part files as one dataset; do not rely on row order.
- Validate against the contract and use the recorded business key for deduplication/joins.
- window_start_utc is the UTC hour start; traffic_unit is vehicles_per_hour.
- average_speed_kmh is always null and must not be treated as zero speed.

### `traffic_features_v1`

- Status: **published_and_verified** (contract rows checked: 40,565; failed: 0; business checks: 19/19).
- Engine: PySpark batch (Spark 4.3.0). Layer: Gold. Version: `1.0.0`.
- Storage: `hdfs://namenode:9000/gold/products/traffic_features_v1`; 485,514 bytes; 3 files; SHA-256 `45bbdf3d0bfdb31289cfbea604b158da7607c930810b172f6f8b04c8cf556e61`.
- Business key: `road_id, window_start_utc`.
- Units: `traffic_volume_target` = vehicles per hour (observed volume during the indexed UTC hour); `lag_1_hour_volume` = vehicles per hour (immediately preceding UTC hour; null when absent); `window_start_utc` = UTC hour start; `hour_of_day_utc` = UTC hour 0-23; `day_of_week_utc` = ISO day of week 1=Monday..7=Sunday; `month_utc` = UTC month 1-12; `is_weekend_utc` = boolean; true for Saturday/Sunday in UTC.
- Source: `uci_metro_traffic`; provenance details are in the catalogue and per-product metadata JSON.

Known limitations:

- Inherits all traffic_hourly_v1 limitations (single I-94 westbound road, no speed, fixed UTC-06:00 interpretation).
- traffic_volume_target is the observed volume during the indexed hour; it is a label, not a feature available at prediction time.
- lag_1_hour_volume is only the immediately preceding hour or null when that hour is absent; no future value or full-dataset statistic is used.
- Temporal split is chronological approximate 80/20 with the recorded UTC cutoff, never random; it is not a cross-road or cross-city generalisation benchmark.
- No weather features, longer lags, or rolling windows are included.

Consumer notes:

- Product version: 1.0.0; contract: contracts/traffic_features_v1.schema.json.
- Read all Parquet part files as one dataset; do not rely on row order.
- Validate against the contract and use the recorded business key for deduplication/joins.
- Use temporal_split (train/test) and the recorded temporal_split_note cutoff for chronological evaluation.
- Traffic_volume_target is the label; lag_1_hour_available indicates whether lag_1_hour_volume is usable.

### `road_image_manifest_v1`

- Status: **published_and_verified** (contract rows checked: 7,481; failed: 0; business checks: 23/23).
- Engine: PyArrow (host-side publication from acquired KITTI label metadata). Layer: Gold. Version: `1.0.0`.
- Storage: `hdfs://namenode:9000/gold/products/road_image_manifest_v1`; 669,101 bytes; 2 files; SHA-256 `ed4631ec820b70294736d2c74712f289b644ca82aacd97b79ea892f1724d2e61`.
- Business key: `image_id`.
- Units: `image_id` = six-digit zero-padded KITTI training image id; `file_size_bytes` = bytes (null because image bytes are unavailable); `object_count` = count of labelled objects parsed from the label file; `image_path_relative` = expected image path relative to a licensed KITTI root (image not present here); `label_path_relative` = label path relative to the KITTI label directory.
- Source: `kitti_object_detection`; provenance details are in the catalogue and per-product metadata JSON.

Known limitations:

- Metadata-only manifest: KITTI image pixels are not downloaded, stored, or redistributed; image_available=false and file_size_bytes/sha256 are null for all 7,481 rows.
- KITTI image download requires registration and a roughly 12 GB image archive; this project acquired only the official object-detection training label archive (7,481 label files).
- image_path_relative records the expected relative path when licensed image files are supplied; it does not assert that image_2/000000.png exists in this project.
- KITTI contains Karlsruhe driving-scene imagery metadata and is unrelated to the I-94 traffic sensor; it must not be joined as traffic counts.
- The KITTI development kit is not acquired (devkit_available=false).

Consumer notes:

- Product version: 1.0.0; contract: contracts/road_image_manifest_v1.schema.json.
- Read all Parquet part files as one dataset; do not rely on row order.
- Validate against the contract and use the recorded business key for deduplication/joins.
- Manifest is metadata-only; join licensed KITTI image_2 files by image_id/image_path_relative only after supplying a licensed copy.
- Filter image_available=true before expecting pixel files; every row here has image_available=false.

### `traffic_window_metrics_v1`

- Status: **published_and_verified** (contract rows checked: 13,000; failed: 0; business checks: 24/24).
- Engine: PyFlink 1.20.5 + Kafka (T04 materialization, published byte-for-byte). Layer: Gold. Version: `1.0.0`.
- Storage: `hdfs://namenode:9000/gold/products/traffic_window_metrics_v1`; 208,211 bytes; 2 files; SHA-256 `b94a30c8b280b5e2031f88a37b44d4a761d89470e6c85fe7f2aa5810994594bb`.
- Business key: `road_id, window_start_utc`.
- Units: `event_count` = count of unique contributing events in the five-minute window; `traffic_count_total` = sum of traffic_count observations in the window; `window_start_utc` = UTC event-time window start (inclusive); `window_end_utc` = UTC event-time window end (exclusive; start + 5 minutes); `watermark_ms` = event-time watermark in epoch milliseconds; `late_event_count` = events (null by contract; late events go to traffic.events.late); `materialized_at_utc` = UTC materialization timestamp.
- Source: `uci_metro_traffic`; provenance details are in the catalogue and per-product metadata JSON.

Known limitations:

- Derived from historical replay of 13,000 genuine contributing UCI-derived Silver events (12,000 initial + 1,000 backfill) plus 1 injected valid event; it is not live traffic.
- Kafka sink guarantee is at-least-once (delivery_guarantee=at_least_once_kafka_sink), never exactly-once; the materialized product has one row per (road_id, window_start_utc) with 0 duplicate emissions collapsed in the final run.
- Expired late events are routed to traffic.events.late and are not counted back; late_event_count is null by contract.
- One accepted open-tail event at 2014-06-08T04:00:00Z remains buffered in Flink window state and is intentionally excluded from the 13,000 materialized rows.
- Covers only I94-WB and five-minute event-time windows; empty windows are absent rather than filled with zeroes.

Consumer notes:

- Product version: 1.0.0; contract: contracts/traffic_window_metrics_v1.schema.json.
- Read all Parquet part files as one dataset; do not rely on row order.
- Validate against the contract and use the recorded business key for deduplication/joins.
- Treat delivery_guarantee as at-least-once; use (road_id, window_start_utc) as the unique key.
- late_event_count is null by contract; the one open-tail event is not in this product.

## Additional datasets

- `tlc_daily_zone_v1`: `additional_analytical_dataset_preserved_not_assessed_as_t07_product`. HDFS `/gold/products/tlc_daily_zone_v1`; rows `6947`. Extra analytical dataset from T03 and listed for inventory completeness only. It is NYC taxi demand, unrelated to I-94 traffic sensor counts, and is never a substitute for any of the four mandatory T07 products.

## Publication, idempotency, and safe replacement

- Publication is performed by `scripts/70_publish_products.ps1` -> `python -m src.products.publish`.
- The two Spark batch products are verified in place and never rewritten by the publisher; only their metadata is formalized.
- `road_image_manifest_v1` is built from the acquired KITTI label metadata CSV and published as a new product directory.
- `traffic_window_metrics_v1` is published as a byte-identical copy of the verified T04 HDFS staging Parquet; the staging file remains untouched and streaming is not rerun.
- Re-running with identical artifacts leaves existing HDFS product directories unchanged and records `unchanged_existing_identical`.
- A differing existing product is refused by default (`PublicationConflictError`). Explicit `--replace-existing` first archives the old HDFS product under `/gold/products/_archive/<product>/<UTC-timestamp>_<id>/` before atomic rename of the replacement.
- Every run performs an independent fresh HDFS download and full PyArrow read-back, writing evidence under `evidence/AC07/`.

## Honest notes

- `average_speed_kmh` is null for every `traffic_hourly_v1` row because UCI has no speed field.
- `image_available=false`, `file_size_bytes=null`, and `sha256=null` for every `road_image_manifest_v1` row; KITTI image pixels are not downloaded or redistributed.
- `late_event_count` is null by contract; the streaming delivery guarantee is at-least-once (`at_least_once_kafka_sink`), never exactly-once; the one accepted open-tail event remains outside the 13,000 materialized rows.
