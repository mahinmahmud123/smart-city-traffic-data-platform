# Data Product Catalogue (T07 / AC07)

Generated at `2026-12-16T03:54:03.800248Z` from independent HDFS read-back.
Project: `smart-city-traffic-data-platform`; student ID: `231091015`.

The four mandatory official T07 products are listed first. Extra analytical
datasets are listed separately and are not counted as mandatory products.

## Official T07 products (4/4 mandatory)

| Product | Version | Engine | Grain / business key | Records | HDFS location | SHA-256 | Contract validation |
|---|---|---|---|---:|---|---|---|
| `traffic_hourly_v1` | `1.0.0` | PySpark batch (Spark 4.3.0) | one row per road_id and UTC hour (direction partition westbound) | 40,565 | `/gold/products/traffic_hourly_v1` | `e58a06f40dfa87bcb70ec1d66626d94bbeb53f2af609408605262912903f622d` | passed (40,565 rows checked, 0 failed) |
| `traffic_features_v1` | `1.0.0` | PySpark batch (Spark 4.3.0) | one row per road_id and UTC hour (feature row; temporal_split partition train/test) | 40,565 | `/gold/products/traffic_features_v1` | `45bbdf3d0bfdb31289cfbea604b158da7607c930810b172f6f8b04c8cf556e61` | passed (40,565 rows checked, 0 failed) |
| `road_image_manifest_v1` | `1.0.0` | PyArrow (host-side publication from acquired KITTI label metadata) | one row per KITTI training image id (metadata-only manifest; no image pixels) | 7,481 | `/gold/products/road_image_manifest_v1` | `ed4631ec820b70294736d2c74712f289b644ca82aacd97b79ea892f1724d2e61` | passed (7,481 rows checked, 0 failed) |
| `traffic_window_metrics_v1` | `1.0.0` | PyFlink 1.20.5 + Kafka (T04 materialization, published byte-for-byte) | one row per road_id and five-minute event-time window | 13,000 | `/gold/products/traffic_window_metrics_v1` | `b94a30c8b280b5e2031f88a37b44d4a761d89470e6c85fe7f2aa5810994594bb` | passed (13,000 rows checked, 0 failed) |

## Product detail

### `traffic_hourly_v1`

- Status: **published_and_verified**; version `1.0.0`; contract `contracts/traffic_hourly_v1.schema.json`.
- Layer/engine: Gold / PySpark batch (Spark 4.3.0).
- Grain: one row per road_id and UTC hour (direction partition westbound).
- Business key: `['road_id', 'window_start_utc']`.
- Created at: `2026-12-16T00:51:36.724377Z` (spark_batch_summary.finished_at_utc); published at `2026-12-16T03:54:03.800248Z`.
- Record count: **40,565**.
- Storage: `hdfs://namenode:9000/gold/products/traffic_hourly_v1` (Parquet, Snappy, 389,879 bytes across 2 files).
- SHA-256: `e58a06f40dfa87bcb70ec1d66626d94bbeb53f2af609408605262912903f622d` (SHA-256 of the single Parquet data file bytes).
- Independent read-back validation: **passed**; 15/15 business checks passed; contract rows checked=40,565, failed=0.

**Units:** `traffic_volume_total` = vehicles per hour (sum of accepted UCI observations in that hour); `observation_count` = count of accepted UCI observations contributing to the hour; `average_speed_kmh` = km/h (null in every row; source has no speed); `window_start_utc` = UTC hour start.

**Schema:**

| Field | Contract type | Parquet type | Required | Nullable |
|---|---|---|---|---|
| `road_id` | `string` | `string` | yes | no |
| `road_name` | `string` | `string` | yes | no |
| `district` | `string` | `string` | yes | no |
| `window_start_utc` | `string` | `timestamp[ns]` | yes | no |
| `traffic_volume_total` | `integer` | `int64` | yes | no |
| `observation_count` | `integer` | `int64` | yes | no |
| `average_speed_kmh` | `['number', 'null']` | `double` | yes | yes |
| `traffic_unit` | `string` | `string` | yes | no |
| `source_id` | `string` | `string` | yes | no |
| `source_license` | `string` | `string` | yes | no |
| `source_timezone` | `string` | `string` | yes | no |
| `product_version` | `string` | `string` | yes | no |
| `direction` | `string` | `dictionary<values=string, indices=int32, ordered=0>` | yes | no |

**Source provenance:**

- `source_id`: `uci_metro_traffic`
- `source_name`: `UCI Metro Interstate Traffic Volume`
- `source_license`: `CC BY 4.0`
- `official_source_page`: `https://archive.ics.uci.edu/dataset/492/metro+interstate+traffic+volume`
- `producer_job`: `spark_traffic_pipeline`
- `spark_application_id`: `app-20261216003712-0005`
- `spark_version`: `4.3.0`
- `batch_summary_file`: `outputs/reports/spark_batch_summary.json`
- `lineage_file`: `outputs/reports/lineage.json`
- `upstream_silver_path`: `hdfs://namenode:9000/silver/uci_traffic_clean`
- `source_rows_accepted`: `40565`
- `upstream_edge`: `uci_traffic_clean -> traffic_hourly_v1`
- `transformation`: `Group accepted UCI observations by road and UTC hour; sum hourly traffic volume and observation_count.`

**Files read back from HDFS:**

| Relative path | Bytes | SHA-256 |
|---|---:|---|
| `_SUCCESS` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `direction=westbound/part-00000-51cd3343-a212-4134-9149-a2aa64530ff2.c000.snappy.parquet` | 389,879 | `e58a06f40dfa87bcb70ec1d66626d94bbeb53f2af609408605262912903f622d` |

**Known limitations:**

- Covers one westbound I-94 segment (I94-WB) in Minnesota; not a city-wide road network.
- average_speed_kmh is null for every row because the UCI source does not publish speed.
- Local source timestamps are interpreted as fixed UTC-06:00 (CST) without daylight-saving adjustment; this interpretation is recorded in source_timezone.
- Traffic volume is not joined to weather in this product; the UCI road and Open-Meteo grid point are different observation semantics.

**Consumer read instructions:**

- Format: Apache Parquet (Snappy), nested partition directories under the HDFS product path for batch products.
- HDFS URI: `hdfs://namenode:9000/gold/products/traffic_hourly_v1`.
- PyArrow: `import pyarrow.parquet as pq; table = pq.read_table('hdfs://namenode:9000/gold/products/traffic_hourly_v1') # with Hadoop filesystem support, or read a local downloaded copy`.
- Local download: `docker exec sctp-student-namenode-1 hdfs dfs -get /gold/products/traffic_hourly_v1 /tmp/traffic_hourly_v1 && docker cp sctp-student-namenode-1:/tmp/traffic_hourly_v1 ./traffic_hourly_v1 && python -c "import pyarrow.parquet as pq; print(pq.read_table('./traffic_hourly_v1').schema)"`.
- Product version: 1.0.0; contract: contracts/traffic_hourly_v1.schema.json.
- Read all Parquet part files as one dataset; do not rely on row order.
- Validate against the contract and use the recorded business key for deduplication/joins.
- window_start_utc is the UTC hour start; traffic_unit is vehicles_per_hour.
- average_speed_kmh is always null and must not be treated as zero speed.

### `traffic_features_v1`

- Status: **published_and_verified**; version `1.0.0`; contract `contracts/traffic_features_v1.schema.json`.
- Layer/engine: Gold / PySpark batch (Spark 4.3.0).
- Grain: one row per road_id and UTC hour (feature row; temporal_split partition train/test).
- Business key: `['road_id', 'window_start_utc']`.
- Created at: `2026-12-16T00:51:36.724377Z` (spark_batch_summary.finished_at_utc); published at `2026-12-16T03:54:03.800248Z`.
- Record count: **40,565**.
- Storage: `hdfs://namenode:9000/gold/products/traffic_features_v1` (Parquet, Snappy, 485,514 bytes across 3 files).
- SHA-256: `45bbdf3d0bfdb31289cfbea604b158da7607c930810b172f6f8b04c8cf556e61` (SHA-256 of the canonical dataset manifest over sorted [relative_path, file_sha256] pairs).
- Independent read-back validation: **passed**; 19/19 business checks passed; contract rows checked=40,565, failed=0.

**Units:** `traffic_volume_target` = vehicles per hour (observed volume during the indexed UTC hour); `lag_1_hour_volume` = vehicles per hour (immediately preceding UTC hour; null when absent); `window_start_utc` = UTC hour start; `hour_of_day_utc` = UTC hour 0-23; `day_of_week_utc` = ISO day of week 1=Monday..7=Sunday; `month_utc` = UTC month 1-12; `is_weekend_utc` = boolean; true for Saturday/Sunday in UTC.

**Schema:**

| Field | Contract type | Parquet type | Required | Nullable |
|---|---|---|---|---|
| `road_id` | `string` | `string` | yes | no |
| `direction` | `string` | `string` | yes | no |
| `window_start_utc` | `string` | `timestamp[ns]` | yes | no |
| `hour_of_day_utc` | `integer` | `int32` | yes | no |
| `day_of_week_utc` | `integer` | `int32` | yes | no |
| `month_utc` | `integer` | `int32` | yes | no |
| `is_weekend_utc` | `boolean` | `bool` | yes | no |
| `traffic_volume_category` | `string` | `string` | yes | no |
| `traffic_volume_target` | `integer` | `int64` | yes | no |
| `lag_1_hour_volume` | `['integer', 'null']` | `int64` | yes | yes |
| `lag_1_hour_available` | `boolean` | `bool` | yes | no |
| `target_definition` | `string` | `string` | yes | no |
| `temporal_split_note` | `string` | `string` | yes | no |
| `product_version` | `string` | `string` | yes | no |
| `temporal_split` | `string` | `dictionary<values=string, indices=int32, ordered=0>` | yes | no |

**Source provenance:**

- `source_id`: `uci_metro_traffic`
- `source_name`: `UCI Metro Interstate Traffic Volume`
- `source_license`: `CC BY 4.0`
- `official_source_page`: `https://archive.ics.uci.edu/dataset/492/metro+interstate+traffic+volume`
- `producer_job`: `spark_traffic_pipeline`
- `spark_application_id`: `app-20261216003712-0005`
- `spark_version`: `4.3.0`
- `batch_summary_file`: `outputs/reports/spark_batch_summary.json`
- `lineage_file`: `outputs/reports/lineage.json`
- `upstream_silver_path`: `hdfs://namenode:9000/silver/uci_traffic_clean`
- `source_rows_accepted`: `40565`
- `upstream_product`: `hdfs://namenode:9000/gold/products/traffic_hourly_v1`
- `upstream_edge`: `traffic_hourly_v1 -> traffic_features_v1`
- `transformation`: `Derive UTC calendar features, previous-hour lag from the hourly product (null when absent), and a chronological approximate 80/20 split.`

**Files read back from HDFS:**

| Relative path | Bytes | SHA-256 |
|---|---:|---|
| `_SUCCESS` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `temporal_split=test/part-00000-2a208444-4f2b-4427-9275-211ee6bd3583.c000.snappy.parquet` | 119,791 | `ec91ae9bb92bd6382221962f63e91d0681cb6093e9f9b67a86c95b6e1c815a34` |
| `temporal_split=train/part-00000-2a208444-4f2b-4427-9275-211ee6bd3583.c000.snappy.parquet` | 365,723 | `9edb8891420dbf09a1977d7cc9131b5aa8a9e8a5fe99a181841597d5278f6087` |

**Known limitations:**

- Inherits all traffic_hourly_v1 limitations (single I-94 westbound road, no speed, fixed UTC-06:00 interpretation).
- traffic_volume_target is the observed volume during the indexed hour; it is a label, not a feature available at prediction time.
- lag_1_hour_volume is only the immediately preceding hour or null when that hour is absent; no future value or full-dataset statistic is used.
- Temporal split is chronological approximate 80/20 with the recorded UTC cutoff, never random; it is not a cross-road or cross-city generalisation benchmark.
- No weather features, longer lags, or rolling windows are included.

**Consumer read instructions:**

- Format: Apache Parquet (Snappy), nested partition directories under the HDFS product path for batch products.
- HDFS URI: `hdfs://namenode:9000/gold/products/traffic_features_v1`.
- PyArrow: `import pyarrow.parquet as pq; table = pq.read_table('hdfs://namenode:9000/gold/products/traffic_features_v1') # with Hadoop filesystem support, or read a local downloaded copy`.
- Local download: `docker exec sctp-student-namenode-1 hdfs dfs -get /gold/products/traffic_features_v1 /tmp/traffic_features_v1 && docker cp sctp-student-namenode-1:/tmp/traffic_features_v1 ./traffic_features_v1 && python -c "import pyarrow.parquet as pq; print(pq.read_table('./traffic_features_v1').schema)"`.
- Product version: 1.0.0; contract: contracts/traffic_features_v1.schema.json.
- Read all Parquet part files as one dataset; do not rely on row order.
- Validate against the contract and use the recorded business key for deduplication/joins.
- Use temporal_split (train/test) and the recorded temporal_split_note cutoff for chronological evaluation.
- Traffic_volume_target is the label; lag_1_hour_available indicates whether lag_1_hour_volume is usable.

### `road_image_manifest_v1`

- Status: **published_and_verified**; version `1.0.0`; contract `contracts/road_image_manifest_v1.schema.json`.
- Layer/engine: Gold / PyArrow (host-side publication from acquired KITTI label metadata).
- Grain: one row per KITTI training image id (metadata-only manifest; no image pixels).
- Business key: `['image_id']`.
- Created at: `2026-12-16T03:54:03.800248Z` (T07 publication build timestamp); published at `2026-12-16T03:54:03.800248Z`.
- Record count: **7,481**.
- Storage: `hdfs://namenode:9000/gold/products/road_image_manifest_v1` (Parquet, Snappy, 669,101 bytes across 2 files).
- SHA-256: `ed4631ec820b70294736d2c74712f289b644ca82aacd97b79ea892f1724d2e61` (SHA-256 of the single Parquet data file bytes).
- Independent read-back validation: **passed**; 23/23 business checks passed; contract rows checked=7,481, failed=0.

**Units:** `image_id` = six-digit zero-padded KITTI training image id; `file_size_bytes` = bytes (null because image bytes are unavailable); `object_count` = count of labelled objects parsed from the label file; `image_path_relative` = expected image path relative to a licensed KITTI root (image not present here); `label_path_relative` = label path relative to the KITTI label directory.

**Schema:**

| Field | Contract type | Parquet type | Required | Nullable |
|---|---|---|---|---|
| `image_id` | `string` | `string` | yes | no |
| `image_path_relative` | `string` | `string` | yes | no |
| `label_path_relative` | `string` | `string` | yes | no |
| `file_size_bytes` | `['integer', 'null']` | `int64` | no | yes |
| `image_format` | `string` | `string` | no | no |
| `origin` | `string` | `string` | yes | no |
| `license_note` | `string` | `string` | no | no |
| `split` | `string` | `string` | yes | no |
| `image_available` | `boolean` | `bool` | yes | no |
| `label_available` | `boolean` | `bool` | yes | no |
| `sha256` | `['string', 'null']` | `string` | no | yes |
| `label_sha256` | `['string', 'null']` | `string` | no | yes |
| `object_count` | `integer` | `int64` | yes | no |
| `object_classes` | `string` | `string` | no | no |
| `product_version` | `string` | `string` | yes | no |

**Source provenance:**

- `source_id`: `kitti_object_detection`
- `source_name`: `KITTI Object Detection benchmark - training labels only`
- `source_license`: `KITTI benchmarks are for research use. Image download and benchmark submission require registration. Only label metadata is acquired here; image pixels are not redistributed.`
- `official_source_page`: `https://www.cvlibs.net/datasets/kitti/eval_object.php`
- `registration_url`: `https://www.cvlibs.net/datasets/kitti/user_login.php`
- `labels_archive_download_url`: `https://s3.eu-central-1.amazonaws.com/avg-kitti/data_object_label_2.zip`
- `acquisition_status`: `partial_metadata_only`
- `image_availability`: `False`
- `label_availability`: `True`
- `expected_images`: `7481`
- `images_downloaded`: `0`
- `label_files_acquired`: `7481`
- `source_csv`: `data/raw/kitti/road_image_manifest_source.csv`
- `source_csv_sha256`: `67683db98214ad72c4cc50c1975b1ee277949b2f453ab8f84e99ce3c08ea323b`
- `label_archive`: `data/raw/kitti/data_object_label_2.zip`
- `label_archive_sha256`: `4efc76220d867e1c31bb980bbf8cbc02599f02a9cb4350effa98dbb04aaed880`
- `label_directory`: `data/raw/kitti/label_2`
- `ingestion_manifest`: `data/manifests/kitti_object_detection.manifest.json`
- `retrieved_at_utc`: `2026-12-15T00:38:56.504901Z`
- `transformation`: `Typed Parquet conversion of acquired KITTI label metadata CSV; label file paths, object counts, classes, and SHA-256 digests verified independently against data/raw/kitti/label_2.`
- `manifest_only`: `True`

**Files read back from HDFS:**

| Relative path | Bytes | SHA-256 |
|---|---:|---|
| `_SUCCESS` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `road_image_manifest_v1.parquet` | 669,101 | `ed4631ec820b70294736d2c74712f289b644ca82aacd97b79ea892f1724d2e61` |

**Known limitations:**

- Metadata-only manifest: KITTI image pixels are not downloaded, stored, or redistributed; image_available=false and file_size_bytes/sha256 are null for all 7,481 rows.
- KITTI image download requires registration and a roughly 12 GB image archive; this project acquired only the official object-detection training label archive (7,481 label files).
- image_path_relative records the expected relative path when licensed image files are supplied; it does not assert that image_2/000000.png exists in this project.
- KITTI contains Karlsruhe driving-scene imagery metadata and is unrelated to the I-94 traffic sensor; it must not be joined as traffic counts.
- The KITTI development kit is not acquired (devkit_available=false).

**Consumer read instructions:**

- Format: Apache Parquet (Snappy), nested partition directories under the HDFS product path for batch products.
- HDFS URI: `hdfs://namenode:9000/gold/products/road_image_manifest_v1`.
- PyArrow: `import pyarrow.parquet as pq; table = pq.read_table('hdfs://namenode:9000/gold/products/road_image_manifest_v1') # with Hadoop filesystem support, or read a local downloaded copy`.
- Local download: `docker exec sctp-student-namenode-1 hdfs dfs -get /gold/products/road_image_manifest_v1 /tmp/road_image_manifest_v1 && docker cp sctp-student-namenode-1:/tmp/road_image_manifest_v1 ./road_image_manifest_v1 && python -c "import pyarrow.parquet as pq; print(pq.read_table('./road_image_manifest_v1').schema)"`.
- Product version: 1.0.0; contract: contracts/road_image_manifest_v1.schema.json.
- Read all Parquet part files as one dataset; do not rely on row order.
- Validate against the contract and use the recorded business key for deduplication/joins.
- Manifest is metadata-only; join licensed KITTI image_2 files by image_id/image_path_relative only after supplying a licensed copy.
- Filter image_available=true before expecting pixel files; every row here has image_available=false.

### `traffic_window_metrics_v1`

- Status: **published_and_verified**; version `1.0.0`; contract `contracts/traffic_window_metrics_v1.schema.json`.
- Layer/engine: Gold / PyFlink 1.20.5 + Kafka (T04 materialization, published byte-for-byte).
- Grain: one row per road_id and five-minute event-time window.
- Business key: `['road_id', 'window_start_utc']`.
- Created at: `2026-12-16T02:55:39.539934Z` (max(materialized_at_utc) from materialized streaming rows); published at `2026-12-16T03:54:03.800248Z`.
- Record count: **13,000**.
- Storage: `hdfs://namenode:9000/gold/products/traffic_window_metrics_v1` (Parquet, Snappy, 208,211 bytes across 2 files).
- SHA-256: `b94a30c8b280b5e2031f88a37b44d4a761d89470e6c85fe7f2aa5810994594bb` (SHA-256 of the single Parquet data file bytes).
- Independent read-back validation: **passed**; 24/24 business checks passed; contract rows checked=13,000, failed=0.

**Units:** `event_count` = count of unique contributing events in the five-minute window; `traffic_count_total` = sum of traffic_count observations in the window; `window_start_utc` = UTC event-time window start (inclusive); `window_end_utc` = UTC event-time window end (exclusive; start + 5 minutes); `watermark_ms` = event-time watermark in epoch milliseconds; `late_event_count` = events (null by contract; late events go to traffic.events.late); `materialized_at_utc` = UTC materialization timestamp.

**Schema:**

| Field | Contract type | Parquet type | Required | Nullable |
|---|---|---|---|---|
| `delivery_guarantee` | `string` | `string` | yes | no |
| `engine_status` | `string` | `string` | yes | no |
| `event_count` | `integer` | `int64` | yes | no |
| `late_data_policy` | `string` | `string` | yes | no |
| `late_event_count` | `['integer', 'null']` | `null` | yes | yes |
| `product_version` | `string` | `string` | yes | no |
| `road_id` | `string` | `string` | yes | no |
| `source_label` | `string` | `string` | yes | no |
| `traffic_count_total` | `integer` | `int64` | yes | no |
| `watermark_ms` | `integer` | `int64` | yes | no |
| `window_end_utc` | `string` | `string` | yes | no |
| `window_start_utc` | `string` | `string` | yes | no |
| `materialized_at_utc` | `string` | `string` | yes | no |

**Source provenance:**

- `source_id`: `uci_metro_traffic`
- `source_name`: `UCI Metro Interstate Traffic Volume via Silver replay`
- `source_license`: `CC BY 4.0`
- `source_label`: `historical_source_replay`
- `streaming_engine`: `Apache Flink 1.20.5 (PyFlink) with Kafka connector 3.4.0-1.20`
- `streaming_engine_status`: `live_flink`
- `delivery_guarantee`: `at_least_once_kafka_sink`
- `delivery_guarantee_statement`: `at-least-once Kafka sink; not exactly-once`
- `upstream_silver_path`: `/silver/uci_traffic_clean`
- `replay_topics`: `["traffic.events", "traffic.window.metrics", "traffic.events.invalid", "traffic.events.late", "traffic.events.duplicate"]`
- `source_staging_file`: `/gold/staging/streaming/traffic_window_metrics_v1/traffic_window_metrics_v1.parquet`
- `source_staging_sha256`: `b94a30c8b280b5e2031f88a37b44d4a761d89470e6c85fe7f2aa5810994594bb`
- `ac04_summary_file`: `evidence/AC04/streaming_summary.json`
- `ac04_local_parquet`: `outputs/streaming/traffic_window_metrics_v1.parquet`
- `producer_counts`: `{"accepted_buffered_in_open_windows_at_end": 1, "backfill_acked": 1000, "genuine_source_events_contributing": 12999, "initial_replay_acked": 12008, "injected_valid_contributing": 1}`
- `transformation`: `Byte-for-byte copy of verified T04 HDFS staging Parquet to the official Gold product path; streaming was not rerun and staging was preserved.`

**Files read back from HDFS:**

| Relative path | Bytes | SHA-256 |
|---|---:|---|
| `_SUCCESS` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `traffic_window_metrics_v1.parquet` | 208,211 | `b94a30c8b280b5e2031f88a37b44d4a761d89470e6c85fe7f2aa5810994594bb` |

**Known limitations:**

- Derived from historical replay of 13,000 genuine contributing UCI-derived Silver events (12,000 initial + 1,000 backfill) plus 1 injected valid event; it is not live traffic.
- Kafka sink guarantee is at-least-once (delivery_guarantee=at_least_once_kafka_sink), never exactly-once; the materialized product has one row per (road_id, window_start_utc) with 0 duplicate emissions collapsed in the final run.
- Expired late events are routed to traffic.events.late and are not counted back; late_event_count is null by contract.
- One accepted open-tail event at 2014-06-08T04:00:00Z remains buffered in Flink window state and is intentionally excluded from the 13,000 materialized rows.
- Covers only I94-WB and five-minute event-time windows; empty windows are absent rather than filled with zeroes.

**Consumer read instructions:**

- Format: Apache Parquet (Snappy), nested partition directories under the HDFS product path for batch products.
- HDFS URI: `hdfs://namenode:9000/gold/products/traffic_window_metrics_v1`.
- PyArrow: `import pyarrow.parquet as pq; table = pq.read_table('hdfs://namenode:9000/gold/products/traffic_window_metrics_v1') # with Hadoop filesystem support, or read a local downloaded copy`.
- Local download: `docker exec sctp-student-namenode-1 hdfs dfs -get /gold/products/traffic_window_metrics_v1 /tmp/traffic_window_metrics_v1 && docker cp sctp-student-namenode-1:/tmp/traffic_window_metrics_v1 ./traffic_window_metrics_v1 && python -c "import pyarrow.parquet as pq; print(pq.read_table('./traffic_window_metrics_v1').schema)"`.
- Product version: 1.0.0; contract: contracts/traffic_window_metrics_v1.schema.json.
- Read all Parquet part files as one dataset; do not rely on row order.
- Validate against the contract and use the recorded business key for deduplication/joins.
- Treat delivery_guarantee as at-least-once; use (road_id, window_start_utc) as the unique key.
- late_event_count is null by contract; the one open-tail event is not in this product.

## Additional analytical datasets (not T07 mandatory products)

### `tlc_daily_zone_v1`

- Status: `additional_analytical_dataset_preserved_not_assessed_as_t07_product`; official T07 product: `False`.
- HDFS location: `/gold/products/tlc_daily_zone_v1`; rows: `6947`; engine: PySpark batch (Spark 4.3.0).
- Source: nyc_tlc_trips (NYC yellow taxi trips 2024-01); T03 daily zone aggregation.
- Note: Extra analytical dataset from T03 and listed for inventory completeness only. It is NYC taxi demand, unrelated to I-94 traffic sensor counts, and is never a substitute for any of the four mandatory T07 products.

## Validation and read-back

- `evidence/AC07/product_readback_verification.json`: all four products passed = `True`.
- `evidence/AC07/contract_validation.json`: full-row contract validation over actual read-back rows.
- `evidence/AC07/checksums.json`: every HDFS file's size and SHA-256.
- `evidence/AC07/hdfs_gold_products_listing.txt`: final HDFS listing.

## Safe replacement procedure

1. Re-running the publisher is idempotent: an identical existing HDFS product is left untouched (`unchanged_existing_identical`).
2. If an existing product differs, publication is refused by default with `PublicationConflictError`; nothing is overwritten.
3. Only with an explicit `--replace-existing` flag is the old HDFS directory archived under `/gold/products/_archive/<product>/<UTC-timestamp>_<id>/`, then the staged replacement is atomically renamed into place.
4. Every run re-downloads all four products from HDFS and writes fresh read-back evidence before updating the catalogue.
