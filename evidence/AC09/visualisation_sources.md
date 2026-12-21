# AC09 visualisation source mapping

SCTP dashboard screenshots were captured from the running local Streamlit
application at `http://127.0.0.1:8501` on 2026-12-17. Each visible element
reads a verified local read-back copy, machine-readable report, or preserved
evidence JSON/XML; no hard-coded business metrics or synthetic series are used.
The full field-level trace (fields, transformations, units, filters and
limitations for all 22 visualisation entries) is `docs/VISUALISATION_SOURCE_TRACE.md`,
generated from `src/visualisation/data/source_trace.py` and also rendered in each
page's **Data source & traceability** section.

## Screenshots

| File | Page | Verified capture state |
|---|---|---|
| `evidence/AC09/dashboard.png` | Overview | Identity header, KPI cards, source coverage, official product summary, acceptance matrix |
| `evidence/AC09/page_traffic_analytics.png` | Traffic Analytics | Actual-field filters, KPI row and hourly profile chart |
| `evidence/AC09/page_streaming_analytics.png` | Streaming Analytics | Historical Kafka/Flink Event Replay label, delivery boundary, window metrics |
| `evidence/AC09/page_data_products.png` | Data Products | Four-product verification table, KITTI metadata-only disclosure and manifest sample |
| `evidence/AC09/page_quality_performance.png` | Quality & Performance | UCI/TLC/weather reconciliation, quarantine reason charts, provenance |

## Visualisation-to-artifact mapping

| Figure / element | Source artifact / product | Producing job |
|---|---|---|
| Brand header, identity, KPI cards | `configs/pipeline.yaml`, `outputs/reports/spark_batch_summary.json`, `outputs/streaming/streaming_evidence.json`, `outputs/products/product_catalog.json` | Ingestion, Spark batch, streaming replay, product publication |
| Source inventory table | `outputs/reports/source_inventory.json` | T01 ingestion |
| Official products table and product metadata | `outputs/products/product_catalog.json` (verified against `evidence/AC07/readback_copies/` and `contracts/*.schema.json`) | T07 publication/read-back |
| Acceptance criteria panel | `evidence/acceptance_matrix.json` | Acceptance checker |
| Last verified run status table | `spark_batch_summary.json`, `streaming_evidence.json`, `evidence/AC08/recovery/recovery_verification.json`, `evidence/AC08/rerun/idempotency_summary.json`, `evidence/_tests/*.xml` | Recorded pipeline evidence |
| Traffic filters (date, UTC hour, day type, road, direction) | `traffic_hourly_v1` / `traffic_features_v1` actual contract fields | T03/T07 |
| Hourly traffic profile | `traffic_hourly_v1`: `window_start_utc`, `traffic_volume_total` | `scripts/30_run_batch.ps1` |
| Monthly traffic trend | `traffic_hourly_v1` aggregated to UTC month | `scripts/30_run_batch.ps1` |
| Hour-of-day box plot and volume histogram | `traffic_hourly_v1`: `window_start_utc`, `traffic_volume_total` | `scripts/30_run_batch.ps1` |
| Weekday vs weekend comparison | `traffic_features_v1`: `is_weekend_utc`, `traffic_volume_target` | `scripts/30_run_batch.ps1` |
| Feature temporal-split summary | `traffic_features_v1`: `temporal_split`, `traffic_volume_category`, `lag_1_hour_available`, `temporal_split_note` (32,128 train / 8,437 test) | `scripts/30_run_batch.ps1` |
| Historical replay banner and window KPIs | `traffic_window_metrics_v1`, `outputs/streaming/streaming_evidence.json` | T04 PyFlink/Kafka replay + `scripts/60_materialize_streaming.ps1` |
| Event-time window trend, distributions, event-count chart | `traffic_window_metrics_v1`: `window_start_utc`, `traffic_count_total`, `event_count`, `road_id` | T04 replay + T07 publication |
| Delivery boundary, side-topic table, recovery case table/excerpts | `streaming_evidence.json`, `evidence/AC08/recovery/recovery_verification.json`, `02_savepoint.txt`, `04_kafka_outage.txt`, `06_resume_from_savepoint.txt`, `09_duplicate_resend.txt` | T04/T08 evidence |
| Four-product verification table and product expanders | Catalog + live SHA-256/row-count/full-row contract validation of `evidence/AC07/readback_copies/<product>/` and `contracts/<product>.schema.json` | T07 publication/read-back |
| KITTI metadata-only disclosure | `road_image_manifest_v1` (7,481 rows, `image_available=false` for all, 0 images, 0 sizes/SHA-256) + `evidence/AC07/kitti_limitations.json` | T07 publication |
| Additional dataset disclosure | `outputs/products/product_catalog.json` → `additional_datasets.tlc_daily_zone_v1` | T03/T07 |
| UCI/TLC/weather reconciliation and quarantine reason charts | `outputs/reports/quality_report.json`, `outputs/reports/spark_batch_summary.json` | T03/T05 |
| Executable quality rules | `outputs/reports/quality_report.json` → `uci.rules`, `tlc.rules` | T05 |
| Provenance and lineage tables | `outputs/reports/source_inventory.json`, `outputs/reports/lineage.json` | T01/T03/T05 |
| Spark SQL Q1–Q5 charts and summary | `outputs/reports/spark_batch_summary.json` → `sql_analyses`; `outputs/reports/sql/q1_hourly_volume_profile.csv` … `q5_tlc_weekday_weekend.csv` | Spark SQL T03 |
| Performance KPI cards and box plots | `outputs/benchmarks/benchmark_report.json` (CSV median 0.479 s, Parquet 0.205 s ≈ 2.34× faster, ≈ 3.97× smaller; partitioned 0.203 s vs unpartitioned 0.206 s with little measured improvement) | T06 benchmark (`scripts/40_run_benchmark.ps1`) |

## Exception / recovery case shown in the dashboard

- Producer failure while Kafka was stopped: `evidence/AC08/recovery/04_kafka_outage.txt`
- Savepoint completion: `evidence/AC08/recovery/02_savepoint.txt`
- Resume from savepoint: `evidence/AC08/recovery/06_resume_from_savepoint.txt`
- Running job after resume: `evidence/AC08/recovery/07_job_after_resume.txt`
- Duplicate re-send routed after restart: `evidence/AC08/recovery/09_duplicate_resend.txt`
- Consolidated verification: `evidence/AC08/recovery/recovery_verification.json`
  (`passed=true`, 12,000 → 13,000 metrics offsets, 1,000 new distinct window rows
  after resume, duplicate routing confirmed)

The dashboard labels streaming as **Historical Kafka/Flink Event Replay** with
an **at-least-once** Kafka sink and never claims exactly-once or live/running
service status. KITTI is disclosed as metadata-only with no image previews.

## Verification artifacts

- `evidence/AC09/dashboard_test_report.json` — machine-readable verification report
- `evidence/AC09/dashboard_startup.log` — actual launcher preflight and startup output
- `evidence/AC09/README.md` — how to open, re-run, and re-capture
