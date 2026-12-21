# Data Contracts

The authoritative machine-readable contracts are in `contracts/*.schema.json`.
This document explains the grain, semantics, and quality rules in reviewer-facing
language. Validation code: `src/products/validate.py`; independent read-back:
`src/products/verify.py`; publication and safe HDFS transfer:
`src/products/publish.py` via `src/products/hdfs_store.py`, driven by
`scripts/70_publish_products.ps1`.

The formal machine-readable catalogue with version, schema/types, units,
granularity, business key, provenance, creation timestamp, record count,
storage location, SHA-256, validation status, limitations, and consumer read
instructions is `outputs/products/product_catalog.json` (copy under
`evidence/AC07/` and HDFS `/gold/products/_catalog/`), rendered for humans in
`docs/DATA_PRODUCTS.md` and `docs/DATA_PRODUCT_CATALOGUE.md`.

## 1. Product overview

| Product | Grain | Engine | Layer | Semantics |
|---|---|---|---|---|
| `traffic_hourly_v1` | one road × UTC hour | PySpark | Gold | Sum of accepted UCI observations in the hour |
| `traffic_features_v1` | one road × UTC hour | PySpark | Gold | Time-safe features and chronological split |
| `road_image_manifest_v1` | one image id | PyArrow | Gold | Metadata-only KITTI inventory |
| `traffic_window_metrics_v1` | one road × 5-min event-time window | PyFlink | Gold | Streaming counts from historical replay |

## 2. `traffic_hourly_v1`

| Field | Type | Rule |
|---|---|---|
| `road_id` | string | non-empty, `I94-WB` |
| `road_name` | string | `Interstate 94` |
| `district` | string | `Minnesota` |
| `direction` | enum | `westbound` |
| `window_start_utc` | date-time | UTC hour start |
| `traffic_volume_total` | integer ≥ 0 | sum of accepted volumes |
| `observation_count` | integer ≥ 1 | rows contributing to the hour |
| `average_speed_kmh` | number/null | null: source has no speed |
| `traffic_unit` | const | `vehicles_per_hour` |
| `source_id` | const | `uci_metro_traffic` |
| `source_license` | string | CC BY 4.0 citation |
| `source_timezone` | string | documents fixed UTC−06:00 interpretation |
| `product_version` | semver | `1.0.0` |

## 3. `traffic_features_v1`

| Field | Type | Rule |
|---|---|---|
| `road_id` | string | non-empty |
| `direction` | enum | `westbound` |
| `window_start_utc` | date-time | UTC hour start |
| `hour_of_day_utc` | integer 0–23 | derived from UTC |
| `day_of_week_utc` | integer 1–7 | ISO Monday=1 |
| `month_utc` | integer 1–12 | derived from UTC |
| `is_weekend_utc` | boolean | Saturday or Sunday in UTC |
| `traffic_volume_category` | enum | `low` < 1,000, `medium` < 3,000, else `high` |
| `traffic_volume_target` | integer ≥ 0 | same value as hourly product |
| `lag_1_hour_volume` | integer/null | previous hour only; null if absent |
| `lag_1_hour_available` | boolean | `lag_1_hour_volume IS NOT NULL` |
| `target_definition` | string | explains prediction time |
| `temporal_split` | enum | `train` / `test` |
| `temporal_split_note` | string | approximate UTC cutoff |
| `product_version` | semver | `1.0.0` |

**Leakage rule.** Features for an hour may only use information available at the
start of that hour. No future value, random split, or full-dataset statistic is
used.

## 4. `road_image_manifest_v1`

| Field | Type | Rule |
|---|---|---|
| `image_id` | 6-digit string | KITTI training id |
| `image_path_relative` | string | `image_2/<id>.png` |
| `label_path_relative` | string | `label_2/<id>.txt` |
| `file_size_bytes` | integer/null | null until images are supplied |
| `image_format` | string | `png` |
| `origin` | const | `kitti_object_detection` |
| `license_note` | string | research-use note |
| `split` | string | `train` |
| `image_available` | boolean | **false** in this submission |
| `label_available` | boolean | true |
| `sha256` | hex/null | null for unavailable images |
| `label_sha256` | hex | hash of the label file |
| `object_count` | integer ≥ 0 | parsed from label |
| `object_classes` | string | `|`-joined classes |
| `product_version` | semver | `1.0.0` |

**Integrity statement.** This is not an image corpus. It is a truthful index that
can be enriched after the student registers for KITTI and supplies a licensed
image directory. No pixels are redistributed.

## 5. `traffic_window_metrics_v1`

| Field | Type | Rule |
|---|---|---|
| `road_id` | string | Kafka key |
| `window_start_utc` | date-time | Flink window start |
| `window_end_utc` | date-time | start + 5 minutes |
| `event_count` | integer ≥ 1 | first-seen events only |
| `traffic_count_total` | integer ≥ 0 | sum of `traffic_count` |
| `late_event_count` | integer/null | null by contract; late events go to a side topic |
| `late_data_policy` | string | 60s OOO, 120s lateness |
| `source_label` | const | `historical_source_replay` |
| `watermark_ms` | integer | watermark at emission |
| `engine_status` | const | `live_flink` |
| `product_version` | semver | `1.0.0` |
| `delivery_guarantee` | const | `at_least_once_kafka_sink` |
| `materialized_at_utc` | date-time | read-back timestamp |

## 6. Quality rules

### UCI

| ID | Rule | Severity |
|---|---|---|
| UCI-01 | Required columns present | fatal |
| UCI-02 | `date_time` parses as `yyyy-MM-dd HH:mm:ss` | quarantine |
| UCI-03 | `traffic_volume` integer in [0, 10000] | quarantine |
| UCI-04 | `temp` finite Kelvin in [200, 340] | quarantine |
| UCI-05 | `rain_1h`, `snow_1h` finite and ≥ 0 | quarantine |
| UCI-06 | `clouds_all` integer in [0, 100] | quarantine |
| UCI-07 | One row per `(road_id, event_time_utc)` | duplicate |

### TLC

| ID | Rule | Severity |
|---|---|---|
| TLC-01 | Required columns present | fatal |
| TLC-02 | Timestamps parse; duration > 0 | quarantine |
| TLC-03 | Pickup date inside 2024-01 | quarantine |
| TLC-04 | `trip_distance` in [0, 500] miles | quarantine |
| TLC-05 | `fare_amount` in [0, 2000] USD | quarantine |
| TLC-06 | Location IDs in [1, 265] | quarantine |
| TLC-07 | One row per composite business key | duplicate |

Every row receives **all** applicable reasons. Dispositions are mutually
exclusive and must satisfy `raw = accepted + quarantined + duplicates`.

## 7. Publication and independent read-back

- All four official products live under HDFS `/gold/products/<product>/` and are
  verified by a fresh `hdfs dfs -get` download followed by a full PyArrow read
  and full-row JSON-contract validation (`limit=None`) in
  `evidence/AC07/product_readback_verification.json`. No Spark/Kafka/Flink
  service and no producer in-memory state is trusted.
- Publication is idempotent: an identical existing HDFS product is left untouched
  (`unchanged_existing_identical`); a differing existing product is refused by
  default (`PublicationConflictError`). Only explicit `--replace-existing`
  archives the old product under `/gold/products/_archive/<product>/<UTC>` first
  and then atomically renames a verified staged upload into place.
- `traffic_hourly_v1` and `traffic_features_v1` are verified in place and their
  data directories are never rewritten by the publisher.
- `traffic_window_metrics_v1` is copied byte-for-byte from the verified T04
  staging file
  `/gold/staging/streaming/traffic_window_metrics_v1/traffic_window_metrics_v1.parquet`
  (SHA-256 `b94a30c8b280b5e2031f88a37b44d4a761d89470e6c85fe7f2aa5810994594bb`);
  staging is preserved and streaming is not rerun.
- Metadata/catalogue JSON is stored under `/gold/products/_catalog/`; data
  product directories stay clean of catalogue files.

## 8. Semantics that must not be blurred

- UCI traffic is **one westbound I-94 segment**, not a city network.
- Open-Meteo is **reanalysis weather at a grid point**, not a station reading.
  No factual traffic-weather join is published.
- NYC TLC trips are **taxi demand**, not road-sensor vehicle counts.
- KITTI is **Karlsruhe driving imagery metadata**, unrelated to the I-94 road.
