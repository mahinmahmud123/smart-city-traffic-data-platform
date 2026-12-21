# Data Transformation Report (T03)

Scope: the Spark batch transformations executed for T03/AC03. This report
describes what the job does to each source, the units and time semantics of
every derived column, and which checks make the result auditable. It does not
claim T05 quality acceptance, T06 performance results, or T07 product
publication; those phases remain separate.

Measured evidence: `evidence/AC03/` (`spark_batch_summary.json`,
`quality_report.json`, `spark_submit.log`, `hdfs_output_*`, `samples/`).
Reconciliation figures below are from the final idempotent run.

## 1. Layer model

| Layer | HDFS path | Written by | Meaning |
|---|---|---|---|
| Bronze | `/raw/uci`, `/raw/open_meteo`, `/raw/tlc`, `/raw/kitti` | `25_upload_bronze_t03.ps1` | Byte-identical source copies, replication 3 |
| Silver | `/silver/uci_traffic_clean`, `/silver/weather_hourly_clean`, `/silver/tlc_trips_clean` | Spark batch | Typed, validated, deduplicated rows |
| Staging (T03) | `/gold/t03_analytics/...` | Spark batch | Derived tables used for T03 checks only |
| Quarantine | `/gold/t03_analytics/quality/...` | Spark batch | Rejected rows and duplicate samples |

No file is written to `/gold/products` in `--mode t03`, so the T07 product
catalogue is untouched.

## 2. Time semantics

| Source | Source clock | Conversion applied | Result columns |
|---|---|---|---|
| UCI I-94 | Local Minneapolis time, documented as US Central | `to_utc_timestamp(..., 'Etc/GMT+6')` (fixed UTC-06:00) | `source_local_timestamp`, `event_time_utc` |
| Open-Meteo | Local time in `America/Chicago` | `to_utc_timestamp(..., 'America/Chicago')` | `source_local_timestamp`, `event_time_utc` |
| NYC TLC | Taxi-recorded local New York time | Parsed as timestamp, no offset applied | `pickup_time`, `dropoff_time`, local `pickup_date` / `pickup_hour` / `pickup_day_of_week` |

The UCI fixed offset is a declared simplification: it ignores daylight-saving
shifts, which moves summer UTC hours by one hour but does not change row
counts, validity, or the one-row-per-road-hour grain. The TLC file carries no
timezone field, so its calendar features intentionally use the recorded local
clock; this is stated here rather than silently mixing it with UTC.

## 3. UCI I-94 traffic

Input: `Metro_Interstate_Traffic_Volume.csv`, 48,204 rows, SHA-256
`749c90d7...fce9e`.

Derived columns:

| Column | Type | Unit / definition |
|---|---|---|
| `source_local_timestamp` | timestamp | `date_time` parsed as `yyyy-MM-dd HH:mm:ss` |
| `event_time_utc` | timestamp | local timestamp shifted to UTC by the declared fixed offset |
| `traffic_volume_value` | int | Vehicles per hour (`vehicles_per_hour`) |
| `temperature_kelvin` | double | Kelvin, cast from `temp` |
| `rain_1h_mm`, `snow_1h_mm` | double | Millimetres in the preceding hour |
| `cloud_cover_pct` | int | Percent cloud cover, 0–100 |
| `road_id`, `road_name`, `district`, `direction` | string | Constant `I94-WB`, `Interstate 94`, `Minnesota`, `westbound` |
| `source_timezone` | string | Explicit note on the fixed-offset interpretation |
| `invalid_reason` | string | Pipe-separated rule identifiers; empty means valid |

Rules (`src/batch/rules.py` holds the thresholds):

| Rule | Condition | Severity |
|---|---|---|
| `invalid_time` / `invalid_utc_timestamp` | Timestamp cannot be parsed or converted | quarantine |
| `invalid_traffic_volume` | Null, `< 0`, or `> 10,000` vehicles/h | quarantine |
| `invalid_temperature` | Null, NaN, `< 200 K`, or `> 340 K` | quarantine |
| `invalid_rain` / `invalid_snow` | Null, NaN, or negative | quarantine |
| `invalid_cloud_cover` | Null, `< 0`, or `> 100` percent | quarantine |
| `duplicate_road_hour` | Same `road_id` + `event_time_utc` after the first ranked row | duplicate |

Duplicate handling keeps the lowest traffic-volume row per road-hour so the
choice is deterministic; the remaining rows are written to the duplicate table
with `invalid_reason = duplicate_road_hour`. The source genuinely repeats some
timestamps (7,629 duplicate rows, 40,575 unique timestamps), so this is data
behaviour, not a parsing artefact.

Measured: input 48,204 → valid 40,565, quarantined 10 (all
`invalid_temperature`), duplicates 7,629. `40,565 + 10 + 7,629 = 48,204`.

## 4. Open-Meteo weather

Input: `open_meteo_hourly.csv`, 52,560 rows, 2012-10-02 00:00 to
2018-09-30 23:00 local time.

Typing: every measurement is cast to `double`; `time_local` is parsed and
converted to `event_time_utc` using `America/Chicago`. Units are recorded in
the manifest and repeated here:

| Column | Unit |
|---|---|
| `temperature_2m` | degrees Celsius |
| `relative_humidity_2m` | percent |
| `precipitation`, `rain` | millimetres |
| `snowfall` | centimetres |
| `cloud_cover` | percent |
| `weather_code` | WMO code |
| `wind_speed_10m` | kilometres per hour |

Rows with an unparseable timestamp are counted as `invalid_rows` and excluded;
null measurement counts are profiled per column and written to the run report.
The dataset is reanalysis data for a grid point, not a sensor co-located with
I-94, so it is deliberately **not joined** to traffic in this phase.

Measured: 52,560 input → 52,560 valid, 0 invalid timestamps.

## 5. NYC TLC yellow trips

Input: `yellow_tripdata_2024-01.parquet`, 2,964,624 rows.

Derived columns:

| Column | Type | Unit / definition |
|---|---|---|
| `pickup_time`, `dropoff_time` | timestamp | Source timestamps parsed without offset |
| `pickup_location_id`, `dropoff_location_id` | int | TLC taxi zone IDs, 1–265 |
| `trip_duration_minutes` | double | `(dropoff - pickup) / 60`, rounded to 3 decimals |
| `pickup_date` | date | Local pickup date, used for partitioning |
| `pickup_hour` | int | Local clock hour, 0–23 |
| `pickup_day_of_week` | int | ISO-style 1 (Monday) to 7 (Sunday) |
| `average_speed_mph` | double | `trip_distance / (duration/60)` when duration > 0 |
| `trip_distance` | double | Miles, as published |
| `fare_amount`, `total_amount` | double | US dollars, as published |
| `passenger_count` | int | Reported passengers |
| `payment_type` | int | TLC payment code |

Rules:

| Rule | Condition | Severity |
|---|---|---|
| `invalid_time` | Pickup or dropoff missing/unparseable | quarantine |
| `pickup_outside_period` | Pickup date outside 2024-01-01 (inclusive) to 2024-02-01 (exclusive) | quarantine |
| `nonpositive_duration` | Duration ≤ 0 minutes | quarantine |
| `implausible_duration` | Duration > 1,440 minutes (24 h) | quarantine |
| `invalid_trip_distance` | Null, negative, or > 500 miles | quarantine |
| `invalid_fare_amount` | Null, negative, or > 2,000 USD | quarantine |
| `invalid_location_id` | Either zone outside 1–265 or null | quarantine |
| `duplicate_composite_business_key` | Duplicate `(pickup, dropoff, PULocationID, DOLocationID)` | duplicate |

A row can violate several rules; every reason is retained in
`invalid_reason`, and the sum of per-rule counts can therefore exceed the
quarantined row count.

Measured: input 2,964,624 → valid 2,926,120, quarantined 38,371, duplicates
133. Rule counts: `invalid_fare_amount` 37,454, `nonpositive_duration` 870,
`invalid_trip_distance` 25, `pickup_outside_period` 18,
`implausible_duration` 16. `2,926,120 + 38,371 + 133 = 2,964,624`.

## 6. Feature engineering and leakage control

`traffic_hourly` aggregates accepted UCI rows by road and UTC hour:
`traffic_volume_total` (vehicles/h) and `observation_count`. Because duplicate
road-hours were removed earlier, the observed grain is one row per road-hour.

`traffic_features` adds only time-safe fields:

| Feature | Definition |
|---|---|
| `hour_of_day_utc` | Hour of `window_start_utc`, 0–23 |
| `day_of_week_utc` | ISO-style 1–7 |
| `month_utc` | Calendar month 1–12 |
| `is_weekend_utc` | Saturday or Sunday |
| `traffic_volume_category` | `low` < 1,000, `medium` < 3,000, else `high` vehicles/h |
| `lag_1_hour_volume` | Previous chronological hour's total, **null unless the previous hour exists exactly 3,600 s earlier** |
| `lag_1_hour_available` | Whether the lag exists |
| `traffic_volume_target` | Observed volume for the current hour |
| `temporal_split` | `train` before the approximate 80th-percentile UTC cutoff, else `test` |
| `target_definition` | Human-readable statement of the prediction point |

No future value, global average, or target-derived statistic is used as an
input. The split is chronological, not random, and the cutoff is derived from
valid timestamps only.

## 7. TLC daily zone aggregate

`tlc_daily_zone` groups Silver trips by `(pickup_date, pickup_location_id)`:
`trip_count`, `average_trip_distance_miles`, `average_fare_usd`,
`total_amount_usd`, `passenger_count_total`. Averages and money sums are
computed with decimal arithmetic so repeated runs are byte-identical instead
of varying in double-precision last bits.

## 8. Reconciliation contract

The job raises before writing the summary unless all of these hold:

- UCI: `input = valid + invalid + duplicate`
- Weather: `input = valid + invalid_timestamp`
- TLC: `input = valid + invalid + duplicate`
- `traffic_hourly` rows = `traffic_features` rows
- TLC distinct business records ≥ 1,000,000
- every written table's read-back count equals its computed count

Machine-readable totals are in `spark_batch_summary.json` under
`reconciliation` and `stages`.

## 9. Known limitations

- The UCI fixed UTC-06:00 offset does not model daylight saving.
- TLC timestamps keep the recorded local clock; no offset is invented.
- Weather is reanalysis for a grid point and is not joined to traffic.
- Duplicate detection for TLC uses the published composite key, so two
  genuinely distinct trips with identical pickup/dropoff second and zones are
  collapsed; the count (133) is reported rather than hidden.
- `average_speed_mph` can be implausible when distance or duration is unusual;
  it is descriptive, not filtered further in T03.
