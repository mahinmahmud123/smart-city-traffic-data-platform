# Project Structure — Smart City Traffic Data Platform (SCTP)

**Student ID:** `231091015`  
**Submission directory:** `course-bigdata-analytics/04-projects/231091015/`

This is the directory-level map of the submission package, updated after the
2026-12-17 T09/AC09 dashboard phase (current acceptance **9/9 verified**). Paths
are relative to the project root unless noted otherwise. The 2026-12-16
professionalization audit is in `docs/CLEANUP_AUDIT.md`; naming rules are in
`docs/FILE_NAMING_STANDARD.md`.

## 1. Top-level layout

```text
04-projects/231091015/
├── README.md                  # Main project documentation (21 required sections)
├── compose.yaml               # Base Docker Compose topology and profiles
├── compose.lowmem.yaml        # Low-memory overlay for ~4 GiB Docker VM
├── requirements.txt           # Pinned host Python dependencies
├── .env.example               # Local override template (no secrets)
├── .gitignore                 # Ignores venv, raw/licensed data, caches, logs
├── configs/
│   └── pipeline.yaml          # Official identity, paths, sources, engine settings
├── contracts/                 # Four authoritative JSON Schemas (protected names)
│   ├── traffic_hourly_v1.schema.json
│   ├── traffic_features_v1.schema.json
│   ├── road_image_manifest_v1.schema.json
│   └── traffic_window_metrics_v1.schema.json
├── data/
│   ├── manifests/             # Source manifests + 4-source inventory (JSON)
│   └── raw/                   # Local downloaded/licensed inputs (ignored by Git)
├── deployment/                # Dockerfiles/config for base, Hadoop, Spark, Kafka, Flink, Streamlit
├── docs/                      # Plans, identity, contracts, reports, audit, and naming standard
├── evidence/                  # AC01–AC09 evidence, acceptance matrix, environment and tests
├── outputs/                   # Reports, benchmarks, products, streaming read-back, logs, samples
├── scripts/                   # Numbered PowerShell operator scripts, _common.ps1, dashboard launcher, capture helper
├── .streamlit/config.toml     # Local dashboard theme/headless defaults
├── sql/                       # Five Spark SQL analysis queries (q1–q5)
├── src/                       # Active Python source packages
└── tests/                     # Unit and integration tests
```

Directories intentionally removed during cleanup (empty/unused): `notebooks/`,
`data/local/`, `evidence/AC03/samples_run3/`, and `src/analytics/` (contained
only an empty `__init__.py`). No script, test, contract, or evidence depended on
them. Local environment/cache directories such as `.venv/`, `.pytest_cache/`,
and `__pycache__/` are generated locally and excluded from submission counts.

## 2. Source code (`src/`)

| Path | Responsibility |
|---|---|
| `src/common/` | Configuration loader, logging, manifest/hash helpers, downloads, I/O, Docker helpers |
| `src/ingestion/` | Official source adapters (`uci.py`, `open_meteo.py`, `tlc.py`, `kitti.py`) and `run_ingestion.py` |
| `src/storage/` | HDFS/Spark smoke test (`spark_smoke.py`) |
| `src/batch/` | PySpark traffic pipeline (`spark_traffic_pipeline.py`), rules, benchmark (`benchmark.py`) |
| `src/streaming/` | Kafka replay producer, PyFlink event-time job, event rules, HDFS export/IO, metrics materializer, recovery verifier, streaming summary builder |
| `src/quality/` | Quality rules reference (`rules.py`) and acceptance matrix (`acceptance.py`) |
| `src/products/` | Contract validation (`validate.py`), HDFS store, publisher (`publish.py`), verification |
| `src/visualisation/` | Five-page Streamlit/Plotly dashboard (`dashboard.py`), compatibility wrapper (`app.py`), shared `components/{layout,charts}.py`, and `data/{repository,transforms,source_trace,preflight_cli}.py`; T09/AC09 executed and verified |

`dashboard.py` renders the official page title `Smart City Traffic Data
Platform`, brand `SCTP`, subtitle `Distributed Traffic Analytics and Streaming
Platform`, and Student ID `231091015` from shared constants in
`components/layout.py`. See `docs/DASHBOARD_GUIDE.md`,
`docs/VISUALISATION_SOURCE_TRACE.md`, and `evidence/AC09/`.

## 3. Scripts (`scripts/`)

Numbered operator scripts (`00`–`99`), shared `_common.ps1`, and the dashboard
capture helper form the reproducible runbook. Numbering is preserved:

- Environment/images/data: `00_env_check.ps1`, `05_build_images.ps1`,
  `10_acquire_data.ps1`
- Storage/batch: `20_start_storage.ps1`, `25_upload_bronze_t03.ps1`,
  `30_run_batch.ps1`, `40_run_benchmark.ps1`, `45_stop_batch.ps1`
- Streaming/recovery: `50_start_streaming.ps1`, `55_replay_streaming.ps1`,
  `56_recovery_test.ps1`, `58_rerun_idempotency.ps1`,
  `60_materialize_streaming.ps1`, `65_build_streaming_summary.ps1`
- Products/testing/evidence: `70_publish_products.ps1`, `80_run_tests.ps1`,
  `90_collect_evidence.ps1`
- Dashboard/stop: `90_run_dashboard.ps1` (preflight + Streamlit bound to
  `127.0.0.1`), `95_start_dashboard.ps1` (compatibility alias),
  `92_capture_dashboard.py` (real Chrome/Edge screenshot capture),
  `99_stop_all.ps1`

`58_rerun_idempotency.ps1` was executed twice for AC08; both runs passed and
preserved all four products. Two HDFS restart cycles (`99_stop_all.ps1` +
`20_start_storage.ps1`) also passed. Heavy Spark/Flink profile startup was
blocked by the host RAM guard and is recorded as **BLOCKED** in
`evidence/AC08/rerun/deployment/deployment_verification.json`.

## 4. Contracts and configuration

- `configs/pipeline.yaml` — official identity and project metadata, source
  definitions/licenses, paths, Spark/streaming/quality/performance/deployment
  settings. `project.student_id` is `231091015`.
- `contracts/` — authoritative schemas for the four official products. Evidence
  copies live in `evidence/AC07/schemas/` and must remain identical.
- `.env.example` — optional host-side Kafka/Spark overrides; contains no real
  credentials. A real `.env` is ignored by Git and is not present in this
  audit.

## 5. Data and outputs

| Location | Contents |
|---|---|
| `data/manifests/` | Four source manifests (`uci_metro_traffic`, `open_meteo_archive`, `nyc_tlc_trips`, `kitti_object_detection`) and `source_inventory.json`; mirrored under `evidence/AC01/` |
| `data/raw/` | Downloaded raw datasets and extracted KITTI label files; local/ignored, not redistributed; preserved |
| `outputs/reports/` | Spark batch summary, quality report, source counts/inventory, lineage, Spark status, SQL CSVs/SQL/plans, physical plans; mirrored to relevant AC evidence |
| `outputs/benchmarks/` | `benchmark_report.json`, `performance_runs.csv`, and query plans; mirrored to `evidence/AC06/` |
| `outputs/products/` | Machine catalogue, contract validation, metadata, `road_image_manifest_v1.parquet`, `traffic_window_metrics_v1.parquet`, and preserved sample directories generated by batch script |
| `outputs/streaming/` | Read-back window Parquet/JSONL/sample CSV, replay/summary/evidence JSON, HDFS staging/read-back copies, Silver export |
| `outputs/logs/` | Run logs (`ingestion.log`, batch/benchmark/publish/test logs, streaming/recovery logs) |
| `outputs/samples/` | Spark-generated sample Parquet directories for batch tables |

HDFS (external persistent state, not stored as repository files) holds `/raw/`,
`/silver/`, `/gold/products/` (four official products plus extra
`tlc_daily_zone_v1` and `_catalog/`), `/gold/staging/streaming/`, and
`/benchmark/`. HDFS data and Docker volumes are preserved, never deleted by
cleanup.

## 6. Evidence (`evidence/`)

| Directory | Primary content | Current acceptance state |
|---|---|---|
| `evidence/AC01/` | Acquisition log, four manifests, source inventory | verified |
| `evidence/AC02/` | DFS report, replication config, fsck, raw listing, Spark read/write proof | verified |
| `evidence/AC03/` | Batch summary, logs/plans, SQL outputs, samples, read-back verification and helper script, independent fsck/listings | verified |
| `evidence/AC04/` | Streaming summary/evidence, materialized Parquet, side-topic JSONL, Kafka/Flink output, checkpoints, recovery folder, staging read-back | verified |
| `evidence/AC05/` | Copies of quality report, lineage, supporting checks | verified |
| `evidence/AC06/` | Benchmark report, run CSV, plans, supporting docs link | verified |
| `evidence/AC07/` | Product catalogue/metadata/schemas/reports, read-back copies and verification, checksums, lineage, KITTI limitations, baseline preservation, publication log, HDFS listings/fsck | verified |
| `evidence/AC08/` | `recovery/` mirrored from T04 (passed); `rerun/` baseline, two reruns, publication check, summary, deployment two-cycle verification | verified |
| `evidence/AC09/` | `dashboard.png` (Overview) + four `page_*.png` real captures, `dashboard_test_report.json` (14/14 checks true), `dashboard_startup.log`, `README.md`, `visualisation_sources.md` | verified |
| `evidence/acceptance_matrix.json` | Machine-readable AC01–AC09 matrix (copy in `docs/`) | 9 verified, 0 partial, 0 pending |
| `evidence/_environment/`, `evidence/_tests/` | Environment/build evidence and JUnit test XML | supporting |

Intentional evidence mirrors (AC03/AC05 quality and lineage, AC04/AC08
recovery, AC07 read-back copies, contracts/schema copies, output mirrors) are
preserved. See `docs/EVIDENCE_INDEX.md` for what to open per criterion.

## 7. Documentation map (`docs/`)

| Document | Purpose |
|---|---|
| `PROJECT_IDENTITY.md` | Authoritative identity, dashboard identity, protected semantics |
| `CLEANUP_AUDIT.md` | Inventory before/after cleanup, removed/preserved files, duplicates, broken-reference fixes, verification record |
| `FILE_NAMING_STANDARD.md` | Naming conventions and protected names/exceptions |
| `PROJECT_STRUCTURE.md` | This structure map |
| `PROGRESS.md` | Audited implementation status (9/9 verified) and phase records |
| `REPRODUCIBILITY_REPORT.md` | T08/AC08 idempotency, recovery, and before/after evidence report |
| `DEPLOYMENT_GUIDE.md` | Deployment topology, startup/shutdown commands, verified restart cycles, status labels |
| `TASK_TRACEABILITY.md` | T01–T09 mapping to code, checks, and evidence |
| `EVIDENCE_INDEX.md` | AC01–AC09 evidence index |
| `ARCHITECTURE.md`, `PROJECT_PLAN.md`, `DECISIONS.md`, `RISK_REGISTER.md`, `ENVIRONMENT_REPORT.md` | Design, planning, decisions, risks, measured environment |
| `DATA_CONTRACTS.md`, `DATA_PRODUCTS.md`, `DATA_PRODUCT_CATALOGUE.md` | Product schemas, consumer guide, generated catalogue |
| `DATA_QUALITY_REPORT.md`, `DATA_TRANSFORMATION_REPORT.md`, `SPARK_BATCH_PROCESSING.md` | Quality, transformation semantics, batch execution |
| `STREAMING_DESIGN.md`, `STREAMING_ARCHITECTURE.md`, `STREAMING_PROCESSING_REPORT.md`, `STREAMING_RECOVERY_REPORT.md` | Streaming design, architecture, measured processing and recovery |
| `PERFORMANCE_REPORT.md`, `DASHBOARD_GUIDE.md`, `VISUALISATION_SOURCE_TRACE.md`, `SUBMISSION_CHECKLIST.md`, `IMPLEMENTATION_LOG.md` | Benchmarks, dashboard architecture/guide, 22-entry field-level source trace, submission steps, chronological log |
| `acceptance_matrix.json`, `environment.json` | Machine-readable acceptance and environment snapshots |

## 8. Tests and external workspace boundary

- `tests/unit/` (8 modules) and `tests/integration/` (2 modules) verify rules,
  configuration, manifests/ingestion artifacts, batch reconciliation/SQL,
  streaming events/replay/recovery evidence, benchmark method, product
  publication/contracts, and actual HDFS-read-back Parquet copies.
- Parent workspace items inspected during audit are outside the submission
  package: `_course_reference/` (course reference, untouched),
  `course-bigdata-analytics/` (official repository plus this untracked project),
  `presentation_source_pack/` (unrelated YardOS reference pack, untouched), and
  `code-dispatch.html` (unrelated DispatchService snippet, untouched). None of
  these external items were modified or copied into the submission.
