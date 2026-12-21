# AC03 — Correct Spark transformations

## What to open

| File | Shows |
|---|---|
| `spark_batch_summary.json` | Final run: inputs, valid/invalid/duplicate, outputs, bytes, fingerprints, Spark version/master/app id |
| `batch_run_summary.json` | Final run: mode, elapsed seconds, disk before/after, reconciliation block |
| `batch_full_script.log` | Orchestration log for the 2026-12-16 `-Mode full` run, including `SCRIPT_EXIT=0` |
| `spark_master_apps_after_batch.json` | Spark master application list captured after the batch; includes `app-20261216003712-0005` and the read-back app |
| `hdfs_readback_verification.json` | Independent Spark read-back: 14/14 HDFS Parquet paths readable with exact expected row counts |
| `hdfs_readback_verification.log` | Driver log for the independent read-back |
| `quality_report.json` | Per-rule counts and reconciliation flags |
| `lineage.json` | Source → Silver → Gold nodes and operations |
| `spark_submit.log` | Full driver/executor log for the final run |
| `resource_samples.csv` | Container memory sampled every 15 s during the final run |
| `hdfs_output_listing.txt` | Recursive HDFS listing of Silver and Gold product tables |
| `hdfs_output_sizes.txt` | `hdfs dfs -du -s -h` for each Silver/Gold output |
| `hdfs_output_fsck.txt` | Block/replica health of `/silver`, `/gold/products`, `/gold/quality`, `/gold/analytics` (all HEALTHY, replication 3.0) |
| `hdfs_bronze_*` | Bronze listing, checksums, and fsck |
| `sql/q1..q5*.csv` | Five Spark SQL analysis results |
| `sql/q1..q5*_plan.txt` | Physical plans proving Spark SQL execution |
| `traffic_features_physical_plan.txt` | Window/lag plan for the feature table |
| `samples/` | 200-row Parquet samples read back from the outputs |
| `run1_*`, `run2_*` | Earlier repeat runs, including the 900 MiB run that hit one executor OOM |
| `preflight.txt` | Host RAM, Docker VM, disk, and dataset sizes before launch |

## Reconciliation assertions

The job aborts unless:

- `input = valid + invalid + duplicate` for UCI and TLC;
- `input = valid + invalid_timestamp` for weather;
- hourly rows = feature rows;
- TLC distinct business records ≥ 1,000,000;
- every Parquet read-back count equals the written count.

## Transformation scope

- UCI: type casting, fixed CST→UTC derivation, rule flags, duplicate ranking,
  road-hour aggregation, prior-hour lag, chronological 80/20 split.
- TLC: schema checks, period/duration/range rules, composite-key dedupe, daily
  zone aggregation with decimal arithmetic.
- Weather: typing and timezone conversion only; no traffic join.

## T03 boundary

The default `--mode t03` writes derived tables under
`/gold/t03_analytics/`, not `/gold/products/`. The recorded 2026-12-16
acceptance run used `-Mode full`, so the batch Gold tables were written under
`/gold/products/` (`traffic_hourly_v1`, `traffic_features_v1`,
`tlc_daily_zone_v1`). This is still a batch/AC03 verification; the final T07
four-product publication step (`70_publish_products.ps1`) has not been run.

## Notes

- The TLC analyses demonstrate scale; they are not joined to I-94 traffic.
- `average_speed_kmh` is null because the source has no speed field.
- Duplicate UCI road-hours are genuine in the source (7,629 rows), not a
  parsing artefact.
