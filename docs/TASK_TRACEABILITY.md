# Task Traceability (T01–T09)

Each row maps the instructor task to implementation, automated checks, and the
evidence a reviewer can open. Paths are relative to this project directory.

| Task | Status | Implementation | Automated check | Evidence |
|---|---|---|---|---|
| **T01** Multi-source ingestion | COMPLETED | `src/ingestion/{uci,open_meteo,tlc,kitti}.py`, `run_ingestion.py`, `src/common/download.py`, `manifest.py` | `tests/unit/test_common.py`, `test_inventory.py`, `tests/integration/test_artifacts.py::IngestionArtifactTests` | `evidence/AC01/acquisition.log`, `evidence/AC01/*.manifest.json`, `evidence/AC01/source_inventory.json` |
| **T02** Distributed storage | COMPLETED | `compose.yaml`, `compose.lowmem.yaml`, `deployment/hadoop/conf/*`, `scripts/20_start_storage.ps1`, `src/storage/spark_smoke.py` | `src/quality/acceptance.py::check_storage`; Spark read/write JSON gate | `evidence/AC02/` — DFS report (3 live DataNodes), `replication_config.txt`, `hdfs_fsck.txt`, `hdfs_raw_listing.txt`, `smoke/smoke_compare.txt`, `spark_access.json`, `hdfs_spark_output_fsck.txt`, `docker_service_status.txt`, `disk_usage.txt` |
| **T03** Spark transformations | COMPLETED | `src/batch/spark_traffic_pipeline.py`, `scripts/30_run_batch.ps1`, `sql/q1–q5` | reconciliation + grain equality integration tests; independent Spark read-back of 14 HDFS Parquet paths (all passed) | `outputs/reports/spark_batch_summary.json`, `outputs/reports/sql/`, `evidence/AC03/spark_batch_summary.json`, `evidence/AC03/batch_run_summary.json`, `evidence/AC03/spark_submit.log`, `evidence/AC03/batch_full_script.log`, `evidence/AC03/hdfs_readback_verification.json`, `evidence/AC03/hdfs_output_fsck.txt` |
| **T04** Event-time streaming | COMPLETED | `src/streaming/{replay_producer,flink_traffic_windows,event_rules,hdfs_io,materialize_metrics,verify_recovery,build_streaming_summary}.py`, `scripts/50`–`65` | `test_replay_producer.py`, `test_event_rules.py`, `src.quality.acceptance::check_streaming`; real Kafka/Flink replay + savepoint recovery + HDFS staging SHA-256 read-back (all passed) | `evidence/AC04/streaming_summary.json`, `streaming_evidence.json`, `traffic_window_metrics_v1.parquet`, side-topic JSONL, `recovery/`; `docs/STREAMING_ARCHITECTURE.md`, `STREAMING_PROCESSING_REPORT.md`, `STREAMING_RECOVERY_REPORT.md` |
| **T05** Quality rules | COMPLETED | `src/quality/rules.py` (reference), Spark Column rules, `quality_report.json`, `lineage.json` | 49 unit tests incl. boundary cases; UCI/TLC reconciliation integration tests | `outputs/reports/quality_report.json`, `outputs/reports/lineage.json`, `docs/DATA_QUALITY_REPORT.md`, `evidence/AC05/`, `evidence/AC03/quality_report.json` |
| **T06** Performance | COMPLETED | `src/batch/benchmark.py`, `scripts/40_run_benchmark.ps1` | 4 strategies × ≥3 measured runs + method flags; integration tests pass | `outputs/benchmarks/benchmark_report.json`, `performance_runs.csv`, `plans/`, `evidence/AC06/`, `docs/PERFORMANCE_REPORT.md` |
| **T07** Data products | COMPLETED | `contracts/*.schema.json`, `src/products/{publish,validate,verify,hdfs_store}.py`, `scripts/70_publish_products.ps1` | `test_product_publication.py`, `test_published_products.py` (actual HDFS read-back Parquet copies), `test_artifacts.py::ProductContractTests`, `src.quality.acceptance::check_products` | `evidence/AC07/product_readback_verification.json` (4/4 passed), `product_catalog.json`, `contract_validation.json`, `checksums.json`, `lineage.json`, `kitti_limitations.json`, `reports/<product>_report.json`, `schemas/`, `metadata/`, `readback_copies/`, `hdfs_gold_products_listing.txt`, `hdfs_gold_products_fsck.txt`, `publication_log.jsonl`; `docs/DATA_PRODUCT_CATALOGUE.md`, `docs/DATA_PRODUCTS.md` |
| **T08** Deployment, integration, and reproducibility | COMPLETED | savepoint/outage/resume in `scripts/56_recovery_test.ps1` + `src/streaming/verify_recovery.py`; idempotent ingestion rerun in `scripts/58_rerun_idempotency.ps1`; read-only snapshot/compare/publication verifier in `src/quality/rerun_verification.py`; deployment guide in `docs/DEPLOYMENT_GUIDE.md` | savepoint + resume + outage evidence passed; two reruns passed with source reuse, stable manifests, preserved products, and publication idempotency; two HDFS restart cycles preserved volumes/products; heavy Spark/Flink startup blocked by RAM guard | `evidence/AC08/recovery/`, `evidence/AC08/rerun/idempotency_summary.json`, `before_vs_final_comparison.json`, `publication_idempotency_check.json`, `deployment/deployment_verification.json`, `docs/REPRODUCIBILITY_REPORT.md`, `docs/DEPLOYMENT_GUIDE.md` |
| **T09** Visualisation | COMPLETED | `src/visualisation/dashboard.py` (5 pages), `src/visualisation/app.py` compatibility wrapper, `src/visualisation/components/{layout,charts}.py`, `src/visualisation/data/{repository,transforms,source_trace,preflight_cli}.py`, `scripts/90_run_dashboard.ps1` (alias `scripts/95_start_dashboard.ps1`), `scripts/92_capture_dashboard.py`, `.streamlit/config.toml` | `tests/unit/test_dashboard_data.py`, `tests/integration/test_dashboard_artifacts.py`, `tests/integration/test_dashboard_ui.py` (AppTest 5 pages), `tests/integration` full suite; `src.quality.acceptance::check_visualisation`; `compileall` | `evidence/AC09/dashboard.png`, `page_traffic_analytics.png`, `page_streaming_analytics.png`, `page_data_products.png`, `page_quality_performance.png`, `dashboard_test_report.json`, `dashboard_startup.log`, `README.md`, `visualisation_sources.md`; `docs/VISUALISATION_SOURCE_TRACE.md`, `docs/DASHBOARD_GUIDE.md`; `docs/acceptance_matrix.json` (9/9 verified) |

Status values are defined in `docs/PROGRESS.md`. All nine tasks T01–T09 are
completed and verified by execution evidence.

## Cross-cutting evidence

| Concern | Where |
|---|---|
| Environment / hardware limits | `docs/ENVIRONMENT_REPORT.md`, `evidence/_environment/` |
| Acceptance matrix | `docs/acceptance_matrix.json`, `evidence/acceptance_matrix.json` |
| Test logs | `evidence/_tests/unit_tests.xml`, `integration_tests.xml` |
| Run log | `docs/IMPLEMENTATION_LOG.md`, `outputs/logs/` |
| Design decisions | `docs/DECISIONS.md` |
| Risks | `docs/RISK_REGISTER.md` |
| Project identity | `docs/PROJECT_IDENTITY.md`, `configs/pipeline.yaml`, `README.md` |
| Cleanup and naming audit | `docs/CLEANUP_AUDIT.md`, `docs/FILE_NAMING_STANDARD.md`, `docs/PROJECT_STRUCTURE.md` |

## Notes for the reviewer

- `traffic_hourly_v1` (40,565 rows) and `traffic_features_v1` (40,565 rows) are
  existing batch Gold products written by Spark to HDFS; T07 verifies them in
  place from a fresh HDFS download and never rewrites their data files.
- `road_image_manifest_v1` (7,481 rows, 51,865 objects) is metadata-only by
  design; `image_available=false`, null `file_size_bytes`, and null `sha256` are
  truthful contract-compliant fields, not missing values or a blocker.
- `traffic_window_metrics_v1` (13,000 rows) is published as a byte-identical
  copy of the verified T04 HDFS staging Parquet under `/gold/products/`; the
  staging file is preserved. The Kafka sink guarantee is at-least-once
  (`at_least_once_kafka_sink`), never exactly-once; the one accepted open-tail
  event stays outside the product. Streaming was not rerun.
- `tlc_daily_zone_v1` is an extra analytical dataset catalogued separately under
  `additional_datasets`; only the four products above are official T07 products.
- Recovery (`evidence/AC08/recovery/`) is proven by savepoint state and Kafka
  offset restore, not by a container restart alone. AC08 is completed by the
  separate two-run idempotent ingestion evidence and two HDFS restart cycles in
  `evidence/AC08/rerun/`; heavy Spark/Flink reruns are labelled **BLOCKED** by
  the host RAM guard, not claimed as new execution.
- Q4/Q5 TLC analyses demonstrate the 1M+ record scale but are never joined to
  I-94 traffic.
