# Evidence Index (AC01–AC09) — Smart City Traffic Data Platform (SCTP)

The machine-readable matrix is `evidence/acceptance_matrix.json` (also copied to
`docs/acceptance_matrix.json`). Each folder has a README explaining what to open.
Project identity, cleanup, naming, and structure are documented in
`docs/PROJECT_IDENTITY.md`, `docs/CLEANUP_AUDIT.md`,
`docs/FILE_NAMING_STANDARD.md`, and `docs/PROJECT_STRUCTURE.md`.

| AC | Criterion | Primary evidence | Supporting artifacts |
|---|---|---|---|
| AC01 | Repeatable multi-source ingestion | `evidence/AC01/` | `data/manifests/*.json`, `outputs/reports/source_inventory.json`, `outputs/logs/ingestion.log` |
| AC02 | Verifiable distributed storage readable by Spark | `evidence/AC02/` | `hdfs_dfsadmin_report.txt`, `replication_config.txt`, `hdfs_fsck.txt`, `hdfs_raw_listing.txt`, `smoke/smoke_compare.txt`, `spark_access.json`, `hdfs_spark_output_fsck.txt`, compose files |
| AC03 | Correct Spark transformations | `evidence/AC03/` | `spark_batch_summary.json`, `quality_report.json`, `lineage.json`, `sql/*.csv`, `sql/*_plan.txt` |
| AC04 | Correct event-time windows and recovery | `evidence/AC04/` | `streaming_summary.json` (`status=verified`), `streaming_evidence.json`, `traffic_window_metrics_v1.parquet`, `invalid_events.jsonl`, `late_events.jsonl`, `duplicate_events.jsonl`, Kafka topic describe and configs, Flink job lists/REST status, `recovery/`, `post_stop_environment.txt` |
| AC05 | Data rules identify and handle anomalies | `evidence/AC03/quality_report.json` | `tests/unit/test_quality_rules.py`, `docs/DATA_QUALITY_REPORT.md`, lineage |
| AC06 | Reproducible performance comparison | `evidence/AC06/` | `benchmark_report.json`, `performance_runs.csv`, `plans/*.txt`, `docs/PERFORMANCE_REPORT.md` |
| AC07 | Four consumable data products | `evidence/AC07/` | `product_readback_verification.json` (4/4 passed), `product_catalog.json`, `contract_validation.json`, `counts.json`, `checksums.json`, `lineage.json`, `kitti_limitations.json`, `baseline_preservation.json`, `metadata/*.json`, `reports/*_report.json`, `schemas/*.json`, `readback_copies/` (actual HDFS-downloaded Parquet), `publication_log.jsonl`, `hdfs_gold_products_listing.txt`, `hdfs_gold_products_fsck.txt`, `hdfs_catalog_listing.txt`, `hdfs_staging_listing.txt`, `environment_before.txt`, `environment_after.txt`, `contracts/`, `docs/DATA_PRODUCT_CATALOGUE.md`, `docs/DATA_PRODUCTS.md` |
| AC08 | Recoverable key pipeline | `evidence/AC08/rerun/` | `recovery/` savepoint, cancel, Kafka outage, backfill, resume, duplicate-resend, and verification (passed); `rerun/before/` complete baseline; `runs/run01` and `runs/run02` two idempotent reruns; `before_vs_final_comparison.json`; `publication_idempotency_check.json`; `idempotency_summary.json`; `deployment/deployment_verification.json` with two HDFS restart cycles and explicit BLOCKED labels for heavy profiles |
| AC09 | Traceable visualisation and demonstration | `evidence/AC09/` | Live captures from the running dashboard on `127.0.0.1:8501`: `dashboard.png` (Overview) and `page_traffic_analytics.png`, `page_streaming_analytics.png`, `page_data_products.png`, `page_quality_performance.png`; `dashboard_test_report.json` (14/14 checks true; 85 unit + 52 integration tests passed, 17 + 21 dashboard tests); `dashboard_startup.log` (preflight passed, local URL); `visualisation_sources.md`; `README.md`; `docs/VISUALISATION_SOURCE_TRACE.md` (26 field-level trace entries covering all eight pages, including the X01–X04 extension pages); `docs/DASHBOARD_GUIDE.md`; links to AC08 recovery case (`04_kafka_outage.txt`, `02_savepoint.txt`, `06_resume_from_savepoint.txt`, `07_job_after_resume.txt`, `09_duplicate_resend.txt`); tests `tests/unit/test_dashboard_data.py`, `tests/integration/test_dashboard_artifacts.py`, `tests/integration/test_dashboard_ui.py`. |

## Frontend redesign evidence (2026-12-18)

The **SCTP Intelligence Console** redesign changes presentation only. Real
1920×1080 viewport screenshots of all eight redesigned pages, two real
API-offline captures, the capture log, full browser/viewport checks, AppTest
interaction checks, lazy-open probe and final test logs/JUnit XML are stored
under `evidence/extensions/X04/redesign/`:

- Redesigned pages: `overview.png`, `traffic_analytics.png`,
  `streaming_analytics.png`, `data_products.png`, `quality_performance.png`,
  `mobility_graph_analytics.png`, `semantic_data_discovery.png`,
  `api_explorer.png`.
- Real API-offline state: `api_explorer_offline.png`,
  `semantic_data_discovery_offline.png`.
- Verification records: `capture_log.json`, `browser_verification.json`
  (`all_ok=true` at 1920×1080, 1600×900, 1366×768, 1280×720),
  `interaction_verification.json` (`all_ok=true`), `api_lazy_open_probe.json`.
- Test evidence: `core_unit_tests.{log,xml}` (85 passed),
  `core_integration_tests.{log,xml}` (52 passed),
  `extension_unit_tests.{log,xml}` (10 passed),
  `targeted_ui_tests.{log,xml}` (12 passed: 9 core UI + 3 extension UI).
- Owned service session files: `dashboard_service.{pid,stdout.log,stderr.log}`,
  `api_service.{pid,stdout.log,stderr.log}`.

The original AC09 and X04 evidence under `evidence/AC09/` and
`evidence/extensions/X04/*.png` is preserved unchanged. Design rules are in
`docs/UI_DESIGN_SYSTEM.md`; scope and results are in
`docs/FRONTEND_REDESIGN_REPORT.md`.

## Frontend redesign v2 — HUD corrective pass (2026-12-20)

A second presentation-only corrective pass replaced the first-pass styling with the
component-driven midnight-navy/cyan/teal HUD console. The earlier
`evidence/extensions/X04/redesign/` folder is preserved untouched as the before set.
New evidence is under `evidence/extensions/X04/redesign_v2/`:

- Primary 1920×1080 captures (post-final CSS): `overview.png`,
  `traffic_analytics.png`, `streaming_analytics.png`, `data_products.png`,
  `quality_performance.png`, `mobility_graph_analytics.png`,
  `semantic_data_discovery.png`, `api_explorer.png`; probe metadata in
  `probes/primary_1920x1080.json`.
- Quality & Performance long page: `quality_performance_full.png` (1920×6485),
  `quality_performance_scroll_1.png` … `quality_performance_scroll_8.png`
  (1920×1080, scrollTop `0…5381`), metadata in `quality_performance_full.json`.
- Responsive captures: `responsive/<slug>_{1600x900,1366x768,1280x720}.png`
  (24 PNGs) with `probes_{1600x900,1366x768,1280x720}.json` and `probes_all.json`.
- All 8 primary and all 24 responsive probes report clean layout:
  `topbarClear=true`, `docOverflowX=0`, `mainOverflowX=0`, `clippedCards=0`,
  `offscreenElements=0`, `tablesOverflowing=[]`.
- Final regression command:
  `pytest tests/integration/test_dashboard_ui.py tests/integration/test_extensions_dashboard.py tests/integration/test_dashboard_artifacts.py -q`
  → **24 passed** (2026-12-20).

Capture harness: `scripts/93_capture_redesign_matrix.py`. Full details, memory
readings and limitations are in `docs/FRONTEND_REDESIGN_REPORT.md`.

## How evidence was produced

- Operator scripts write command output directly to the AC folders.
- Spark writes summaries and plans; those files are copied, not retyped.
- The dashboard reads the same artifacts, so a screenshot is traceable.
- `src/quality/acceptance.py` re-checks artifact presence and key values; it
  refuses to mark a criterion verified without the files.

## Review order

1. `README.md` and `docs/PROJECT_PLAN.md`
2. `docs/acceptance_matrix.json`
3. `docs/ARCHITECTURE.md`
4. AC01 → AC09 folders in order
5. `docs/PERFORMANCE_REPORT.md`, `docs/DATA_QUALITY_REPORT.md`,
   `docs/STREAMING_PROCESSING_REPORT.md`, `docs/STREAMING_RECOVERY_REPORT.md`
6. `docs/SUBMISSION_CHECKLIST.md` for remaining human steps
