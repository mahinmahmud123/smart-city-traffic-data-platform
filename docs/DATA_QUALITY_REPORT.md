# Data Quality Report

> Observed counts are copied from `outputs/reports/quality_report.json` after the
> Spark batch run. Rule definitions live in `src/quality/rules.py` and the Spark
> expressions in `src/batch/spark_traffic_pipeline.py`.

## 1. Disposition model

Every input row receives exactly one final disposition:

- **accepted** — passes all rules and wins the duplicate key;
- **quarantined** — violates one or more rules (all reasons retained);
- **duplicate** — valid but not the first row for the business key.

Assertion: `raw = accepted + quarantined + duplicates`. A failure aborts the job.

## 2. UCI traffic

Measured on 48,204 raw rows:

| Rule | Severity | Observed quarantined rows |
|---|---|---|
| invalid_time | quarantine | 0 |
| invalid_traffic_volume | quarantine | 0 |
| invalid_temperature | quarantine | 10 |
| invalid_rain | quarantine | 0 |
| invalid_snow | quarantine | 0 |
| invalid_cloud_cover | quarantine | 0 |
| duplicate_road_hour | duplicate | 7,629 |

Reconciliation: **48,204 = 40,565 accepted + 10 quarantined + 7,629 duplicates**
(`uci.reconciliation_passed = true`). The 7,629 repeated road-hours are genuine
source behaviour, not a parsing artefact.

## 3. NYC TLC

Measured on 2,964,624 raw rows:

| Rule | Severity | Observed rows |
|---|---|---|
| invalid_time | quarantine | 0 |
| pickup_outside_period | quarantine | 18 |
| nonpositive_duration | quarantine | 870 |
| implausible_duration (> 24 h) | quarantine | 16 |
| invalid_trip_distance | quarantine | 25 |
| invalid_fare_amount | quarantine | 37,454 |
| invalid_location_id | quarantine | 0 |
| duplicate composite key | duplicate | 133 |

Reconciliation: **2,964,624 = 2,926,120 accepted + 38,371 quarantined + 133
duplicates** (`tlc.reconciliation_passed = true`). A quarantined row can violate
several rules, so the per-rule counts sum to more than 38,371. The accepted
distinct business records count is **2,926,120**, above the 1,000,000 threshold.

## 4. Weather

- Open-Meteo rows are type-standardised and converted to UTC.
- Measured: **52,560 input, 52,560 valid, 0 invalid timestamps**; read-back count
  equals the Silver count.
- No traffic join is published; the source is reanalysis, not a station.

## 5. Reproducible anomaly cases

Unit tests exercise boundaries without a cluster:

- volume `0` and `10000` accepted; `-1` and `10001` rejected;
- temperature `199.9` and `340.1` rejected;
- cloud cover `101` rejected;
- negative rain/snow rejected;
- invalid timestamp rejected;
- TLC dropoff equal to pickup rejected;
- pickup outside January rejected;
- distance `0` and `500` accepted; `500.1` rejected;
- location `0` and `266` rejected;
- negative fare rejected;
- reconciliation detects a missing row.

Streaming anomalies are injected by the replay producer and are explicitly
labelled: duplicate event id, expired late event, missing field, unparseable
timestamp.

## 6. Lineage

`outputs/reports/lineage.json` lists every source, Silver, and Gold node with row
counts and every edge with its operation. The dashboard renders the same file.

## 7. Known limitations

- UCI is one road segment; quality rules cannot detect sensor-wide outages that
  look like low volume.
- The TLC location range `[1, 265]` matches the published zone lookup; future
  zone changes would require a new rule version.
- Duplicate detection for TLC uses a composite key; two genuinely identical
  trips with the same second-resolution timestamps and zones would be collapsed.
