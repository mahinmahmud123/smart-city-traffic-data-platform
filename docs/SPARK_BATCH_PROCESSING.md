# Spark Batch Processing (T03)

This document describes the batch layer executed for T03/AC03: what runs,
where it runs, how memory is bounded, how the outputs reconcile, and how to
reproduce the run. T04–T09 (streaming, performance, products, recovery,
dashboard) are out of scope here.

## 1. Scope

Processed sources:

| Source | Bronze path | Format | Rows |
|---|---|---|---|
| UCI Metro Interstate Traffic Volume | `/raw/uci/Metro_Interstate_Traffic_Volume.csv` | CSV | 48,204 |
| Open-Meteo historical weather | `/raw/open_meteo/open_meteo_hourly.csv` | CSV | 52,560 |
| NYC TLC yellow trips 2024-01 | `/raw/tlc/yellow_tripdata_2024-01.parquet` | Parquet | 2,964,624 |
| KITTI road-image manifest | `/raw/kitti/road_image_manifest_source.csv` | CSV | metadata only |

KITTI images are not available (registration + ~12 GB), so only the manifest is
stored; no KITTI image pipeline is claimed.

## 2. Topology and versions

- HDFS: 1 NameNode + 3 DataNodes, replication 3, block size 128 MiB, default FS
  `hdfs://namenode:9000`.
- Spark 4.3.0 standalone: 1 master, 1 worker with 2 cores.
- Driver runs in client mode inside the `spark-master` container.
- The batch profile runs alongside HDFS; storage containers stay up because
  they own the persistent volumes.

Host ports 8080/8081 were already bound by an unrelated local service, so the
Spark UIs are published on **18080** (master) and **18081** (worker) through
`compose.lowmem.yaml`. Container-internal ports are unchanged.

## 3. Resource envelope

| Component | Limit |
|---|---|
| Host RAM | 7.92 GiB total; ≥1.5 GiB available required before launch |
| Docker VM | 3.78 GiB, 8 CPUs |
| NameNode | 512 MiB, 1.0 CPU |
| DataNode (each) | 300 MiB, 0.75 CPU |
| Spark master container | 1,200 MiB, 1.0 CPU (master daemon 320 MiB + driver 512 MiB) |
| Spark worker container | 1,350 MiB, 2.0 CPU (daemon 256 MiB + executor) |
| Executor | 750 MiB heap, 2 cores, 8 shuffle partitions |
| Driver | 512 MiB, `maxResultSize` 256 MiB |

The first measured run used a 900 MiB executor and the worker container was
OOM-killed once (exit 137) during the TLC stage; Spark restarted the executor
and completed. The heap was reduced to 750 MiB for the repeat runs, which
completed without an executor loss.

## 4. Code layout

| File | Responsibility |
|---|---|
| `src/batch/spark_traffic_pipeline.py` | Session config, per-source load/validate/transform, features, SQL, reconciliation, reports |
| `src/batch/rules.py` | Dependency-free thresholds and classifiers shared with host unit tests |
| `scripts/25_upload_bronze_t03.ps1` | Start HDFS, idempotent Bronze upload with SHA-256, listings, fsck |
| `scripts/30_run_batch.ps1` | Start Spark, submit the job, capture logs, HDFS output evidence, memory samples |
| `scripts/_common.ps1` | Compose helpers, HDFS helpers, `Invoke-SparkSubmit` |

Key functions: `build_spark`, `standardize_uci`, `split_uci`, `build_hourly`,
`build_features`, `standardize_tlc`, `hdfs_usage`,
`dataframe_fingerprint`, `run`.

## 5. Execution flow

1. Create a memory-bounded `SparkSession` (AQE on, 8 shuffle partitions,
   snappy Parquet, 128 MiB max partition bytes).
2. **UCI**: read CSV, enforce the nine documented columns, parse the timestamp,
   derive UTC, cast measures, flag rule violations, rank duplicates per
   road-hour, persist accepted rows, reconcile, write Silver partitioned by
   `direction`, build `traffic_hourly` and `traffic_features`, read both back.
3. **Weather**: read CSV, enforce the nine documented columns, cast all
   measurements, convert local time to UTC, count invalid timestamps and null
   measurements, reconcile, write Silver partitioned by `year`, read back.
4. **TLC**: read Parquet, enforce required columns, derive duration, speed,
   local calendar fields, flag rules, deduplicate on the composite business key,
   reconcile, write Silver partitioned by `pickup_date`, read back, build the
   daily zone aggregate with decimal arithmetic, read back.
5. Run five Spark SQL analyses, writing CSV, SQL text, physical plan, and
   Parquet for each.
6. Write `quality_report.json`, `lineage.json`, `spark_batch_summary.json`,
   `source_counts.json`, and the physical plans.
7. Stop the session; all writes use `mode("overwrite")`.

## 6. Output layout

In `--mode t03` (default):

```
/silver/uci_traffic_clean/            (partitioned by direction)
/silver/weather_hourly_clean/         (partitioned by year)
/silver/tlc_trips_clean/              (partitioned by pickup_date)
/gold/t03_analytics/traffic_hourly/
/gold/t03_analytics/traffic_features/ (partitioned by temporal_split)
/gold/t03_analytics/tlc_daily_zone/   (partitioned by pickup_date)
/gold/t03_analytics/sql/q1..q5/
/gold/t03_analytics/quality/uci_quarantined/
/gold/t03_analytics/quality/uci_duplicates/
/gold/t03_analytics/quality/tlc_quarantined_sample/
```

`--mode full` keeps the original product paths under `/gold/products`; it was
not used in T03, so no T07 product is published or claimed.

Local samples are written with an explicit `file:///` URI to
`outputs/samples/` and copied to `evidence/AC03/samples/`. Without the scheme,
Spark's `defaultFS` would place them in HDFS.

## 7. Reconciliation

Each stage records `input_rows`, `accepted_rows`, `invalid_rows`,
`duplicate_rows`, `output_rows`, `output_bytes`, `output_files`, and stage
seconds. The job aborts unless:

- `input = accepted + invalid + duplicate` for UCI and TLC;
- `input = accepted + invalid_timestamp` for weather;
- `traffic_hourly` count = `traffic_features` count;
- TLC distinct records ≥ 1,000,000;
- every Parquet read-back equals the computed count.

`output_bytes` is measured recursively with the Hadoop `FileSystem` API,
including partition files and `_SUCCESS` markers.

## 8. Idempotency and repeatability

- All writes overwrite their target paths, so a rerun replaces rather than
  appends.
- `dataframe_fingerprint` computes row count plus a 64-bit sum of
  `hash(all columns)`; the sum is order-independent.
- TLC averages and money sums use decimal arithmetic to avoid
  double-precision summation-order drift.
- Repeat runs are compared on all six fingerprints and on every stage count.

Measured comparison: see section 10.

## 9. Reproduction

```powershell
cd course-bigdata-analytics\04-projects\231091015

# 1. Start HDFS and upload Bronze once (idempotent; does not touch AC02 evidence)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\25_upload_bronze_t03.ps1

# 2. Run the T03 batch (default mode t03)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\30_run_batch.ps1

# 3. Rebuild the acceptance matrix
.\.venv\Scripts\python.exe -m src.quality.acceptance

# 4. Host tests
.\.venv\Scripts\python.exe -m pytest tests\unit -q
.\.venv\Scripts\python.exe -m pytest tests\integration -q

# 5. Stop compute, keep storage volumes
docker compose -f compose.yaml -f compose.lowmem.yaml --profile batch stop spark-worker1 spark-master
```

Evidence is written to `evidence/AC03/`; the JSON summaries are also copied to
`outputs/reports/`.

## 10. Measured results

Final run (clean, 750 MiB executor):

| Stage | Input | Valid | Invalid | Duplicate | Output | Stage time |
|---|---:|---:|---:|---:|---:|---:|
| UCI | 48,204 | 40,565 | 10 | 7,629 | 40,565 | 100.2 s |
| Weather | 52,560 | 52,560 | 0 | 0 | 52,560 | 21.8 s |
| TLC | 2,964,624 | 2,926,120 | 38,371 | 133 | 2,926,120 | 425.2 s |

Derived tables: `traffic_hourly` 40,565 rows; `traffic_features` 40,565 rows;
`tlc_daily_zone` 6,947 rows.

HDFS sizes (logical, before replication):

| Path | Size |
|---|---:|
| `/silver/uci_traffic_clean` | 1.5 MiB |
| `/silver/weather_hourly_clean` | 893.8 KiB |
| `/silver/tlc_trips_clean` | 83.1 MiB |
| `/gold/t03_analytics/traffic_hourly` | 380.7 KiB |
| `/gold/t03_analytics/traffic_features` | 474.1 KiB |
| `/gold/t03_analytics/tlc_daily_zone` | 238.7 KiB |

Total wall-clock time for the final run: 633.5 s on 2 cores. Peak container
memory sampled every 15 s: worker 1,296 MiB of 1,350 MiB; master 799 MiB of
1,200 MiB; NameNode 314 MiB; DataNodes 224–251 MiB.

Idempotency: the two clean runs produced identical counts and identical
fingerprints for `uci_traffic_clean`, `weather_hourly_clean`,
`tlc_trips_clean`, `traffic_hourly`, and `traffic_features`. The earlier
double-based `tlc_daily_zone` fingerprint differed only in summation order;
after switching that aggregate to decimals, the repeat pair matched exactly
(see `run*_spark_batch_summary.json`).

## 11. Operational notes

- Spark SQL plans are large; `spark.sql.debug.maxToStringFields` truncation
  warnings are expected in the driver log.
- `spark_submit.log` records the complete stdout/stderr of the job.
- The one-off exit-137 event in the 900 MiB run is retained in
  `run1_*` evidence; it is reported rather than hidden.
- No HDFS volume was removed, and no `docker system prune` or
  `compose down -v` was executed.
