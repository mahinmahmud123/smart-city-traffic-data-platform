# Progress and Audit

Last audited: **2026-12-17** (Asia/Shanghai). This file records what exists and
what has actually been executed. It is not a plan and it does not estimate a
percentage.

**Current state (2026-12-17):** all nine tasks T01–T09 are **COMPLETED** and the
acceptance matrix is **9 verified (AC01–AC09), 0 partial, 0 pending**
(`python -m src.quality.acceptance` exit 0). T09/AC09 completion details are in
section 14; heavy Spark/Flink reruns remain **BLOCKED** by the host RAM guard
and are not claimed as new execution.

Status vocabulary (exactly one per requirement):

- **COMPLETED** — implemented and independently verified by execution.
- **PARTIAL** — some implementation and some verification exist.
- **NOT STARTED** — no implementation exists.
- **BLOCKED** — a real external or technical blocker prevents progress.
- **NOT VERIFIED** — files exist but execution evidence is absent.

## 1. Docker build result

| Item | Result |
|---|---|
| `sctp/base-jre17:1.0` | **Built successfully** (`evidence/_environment/base_image_build.log`) |
| Base image size | **470 MB** |
| Java in image | `openjdk 17.0.21.1 2026-11-17` |
| Python in image | `Python 3.10.12` |
| `tini` in image | `/usr/bin/tini` present |
| `sctp/hadoop:3.5.0` | **Built**, 2.41 GB; `hdfs version` → Hadoop 3.5.0 |
| `sctp/spark:4.3.0` | **Built**, 1.66 GB; Spark 4.3.0 / Scala 2.13.18 / Python 3.10.12 |
| `sctp/kafka:4.4.0` | **Built**, 747 MB; `kafka-topics.sh --version` → 4.4.0; broker started and logged `Kafka Server started` (`evidence/_environment/kafka_smoke.log`) |
| `sctp/flink:1.20.5` | **Built**, 2.58 GB; `flink --version` → 1.20.5; PyFlink 1.20.5; connector 3.4.0-1.20 (5.6 MB) |
| `sctp/dashboard:1.0` | **Built**, 1.28 GB; Streamlit 1.41.1 / Plotly 5.24.1 / pandas 2.2.3 / pyarrow 18.1.0 |
| Full build log | `evidence/_environment/image_build.log` (all six images, exit 0) |
| Compose validation | all four profiles `config --quiet` → exit 0 (`evidence/_environment/compose_config_check.txt`) |

**Fixed build failure.** The first base-image build failed with
`Package 'less' has no installation candidate` and `Unable to locate package
'tini'`. Reproduced root cause: APT used an **HTTPS** mirror before
`ca-certificates` existed, so every `InRelease` failed certificate verification
and APT used an empty package index. Fixed by bootstrapping over **HTTP**;
GPG package verification remains enabled. `less` (main) and `tini` (universe)
then resolved normally.

All six runtime images build and verify. Each image was smoke-checked (Hadoop
3.5.0, Spark 4.3.0, Kafka 4.4.0, Flink 1.20.5 with PyFlink and the Kafka
connector, Streamlit 1.41.1). Runtime execution status is recorded in the later
sections of this file.

## 2. Hardware and storage (measured)

| Item | Value |
|---|---|
| Host physical memory | 7.92 GiB total; **0.79–0.86 GiB free** before/after T07 publication (below the 1.5 GiB high-memory guard, so only lightweight HDFS CLI + host PyArrow were used) |
| Host free RAM during streaming | lowest sampled value **0.14 GiB** after the 12k replay drain; host remained operational |
| Streaming container peak samples | Kafka 469.4 MiB / 640 MiB; Flink JobManager 346.7 MiB / 750 MiB; Flink TaskManager 637.9 MiB / 1000 MiB |
| Docker VM memory | 4,063,928,320 bytes ≈ **3.78 GiB** |
| Docker VM CPUs | 8 |
| Free disk on C: | **18.35 GiB** free at final T07 snapshot (19.47 GiB before publication; well above the 8 GiB guard) |
| Engine / storage driver | Docker 29.9.3, overlayfs |

## 3. Implemented modules (files exist)

| Area | Files |
|---|---|
| Common | `src/common/{config,logging_utils,manifest,download,io_utils,dockerctl}.py` |
| Ingestion | `src/ingestion/{uci,open_meteo,tlc,kitti,run_ingestion}.py` |
| Batch | `src/batch/spark_traffic_pipeline.py`, `src/batch/benchmark.py` |
| Streaming | `src/streaming/{replay_producer,flink_traffic_windows,materialize_metrics,event_rules,hdfs_io,verify_recovery,build_streaming_summary}.py` |
| Quality | `src/quality/{rules,acceptance}.py` |
| Products | `src/products/{validate,publish,verify,hdfs_store}.py` |
| Dashboard | `src/visualisation/dashboard.py` (5 pages), `app.py` wrapper, `components/{layout,charts}.py`, `data/{repository,transforms,source_trace,preflight_cli}.py`, `sql/q1–q5.sql`, `.streamlit/config.toml` |
| Deployment | `compose.yaml`, `compose.lowmem.yaml`, `deployment/{base,hadoop,spark,kafka,flink,streamlit}/` |
| Operator scripts | `scripts/00`–`99` numbered PowerShell scripts plus `_common.ps1`, `90_run_dashboard.ps1`, `95_start_dashboard.ps1` alias, `92_capture_dashboard.py` |
| Tests | 9 unit modules, 4 integration modules |
| Contracts | 4 JSON Schemas in `contracts/` |

## 4. Working services

Storage is running and healthy at the end of the 2026-12-16 streaming and
recovery verification:

| Service | Container | Status |
|---|---|---|
| NameNode | `sctp-student-namenode-1` | Up, healthcheck **healthy**, safe mode OFF |
| DataNode 1 | `sctp-student-datanode1-1` | Up, registered (`Live datanodes (3)`) |
| DataNode 2 | `sctp-student-datanode2-1` | Up, registered |
| DataNode 3 | `sctp-student-datanode3-1` | Up, registered |

The NameNode exposes `http://localhost:9870` (UI/JMX). On 2026-12-16 the Spark
batch profile ran `scripts/30_run_batch.ps1 -Mode full` as application
`app-20261216003712-0005` and finished with exit code 0. After the batch and
independent Parquet read-back completed, `scripts/45_stop_batch.ps1` stopped
only `spark-worker1` and `spark-master` gracefully (exit 143); they remain
stopped.

The streaming phase then ran Kafka and Flink alongside the always-on HDFS
containers:

- Kafka 4.4.0 and Flink 1.20.5 (JobManager + TaskManager) were started with
  `scripts/50_start_streaming.ps1`; the PyFlink job was submitted as
  `c892b1dd9b95a1b22c1eebc4b0ba14ed`.
- Initial replay (`scripts/55_replay_streaming.ps1`) acked 12,008 records
  (12,000 genuine HDFS Silver events + 8 labelled injections), 0 failed, 0
  retries; Flink drained to 12,000 metrics rows, 5 invalid, 1 late, 1 duplicate.
- The controlled savepoint/outage/resume test (`scripts/56_recovery_test.ps1`)
  passed: savepoint `file:/opt/flink/savepoints/savepoint-c892b1-9092837b660a`,
  initial job cancelled, Kafka outage captured (producer exit 1,
  `NoBrokersAvailable`), 1,000-event backfill produced while Flink was down,
  resumed as job `049035e1da3623744202a5f80b108105`, metrics grew 12,000 →
  13,000, and a re-sent Silver offset-0 event routed to the duplicate topic.
- Final materialization (`scripts/60_materialize_streaming.ps1`) and summary
  (`scripts/65_build_streaming_summary.ps1`) verified 13,000 distinct window
  rows, sum `event_count` 13,000, sum `traffic_count_total` 42,529,890, and
  balanced accounting `13,009 = 5 invalid + 2 duplicate + 1 late + 13,000
  contributing + 1 open-tail buffered`. Durable staging is at
  `/gold/staging/streaming/traffic_window_metrics_v1/traffic_window_metrics_v1.parquet`
  (208,211 bytes, SHA-256 read-back matched); `/gold/products/*` was not
  modified.
- After verification, only `sctp-student-flink-taskmanager-1`,
  `sctp-student-flink-jobmanager-1`, and `sctp-student-kafka-1` were stopped
  (exit 137); the four HDFS containers and all seven named volumes were
  preserved. Streamlit has not been started.

The T07 / AC07 publication phase then ran
`scripts/70_publish_products.ps1` using only the running NameNode/DataNodes,
host Python/PyArrow, and lightweight HDFS CLI operations (no Spark, Kafka, or
Flink started; host free RAM stayed ~0.79–0.86 GiB):

- `road_image_manifest_v1` was built from the acquired KITTI label metadata
  and published atomically under `/gold/products/road_image_manifest_v1`
  (7,481 rows, 669,101-byte Parquet, SHA-256 `ed4631ec...`).
- `traffic_window_metrics_v1` was published byte-for-byte from the verified
  T04 staging file under `/gold/products/traffic_window_metrics_v1`
  (13,000 rows, 208,211-byte Parquet, SHA-256 `b94a30c8...4594bb`); staging was
  preserved and streaming was not rerun.
- The existing Spark batch products `traffic_hourly_v1` and
  `traffic_features_v1`, and the additional dataset `tlc_daily_zone_v1`, were
  verified in place from fresh HDFS downloads and remained byte-identical to
  the pre-publication baseline. Catalogue and metadata JSON were uploaded under
  `/gold/products/_catalog/`.
- Two later runs observed identical existing new products and recorded
  `unchanged_existing_identical` (no overwrite; `_archive/` unused). The
  publisher verifies idempotency, refuses differing existing products unless
  `--replace-existing` archives them first, and performs an independent full
  read-back of all four products on every run.
- Final `hdfs fsck /gold/products`: **HEALTHY**, 3 DataNodes, 48 files,
  43 blocks, avg replication 3.0, 0 missing/corrupt blocks. All seven named
  volumes and the four HDFS containers remain intact; disk free 18.35 GiB;
  Streamlit remains pending. The AC08 rerun was subsequently executed and
  verified; see section 13.

Restart the Spark profile when needed with:

```powershell
docker compose -f compose.yaml -f compose.lowmem.yaml --profile batch up -d spark-master spark-worker1
python -m src.quality.acceptance
```

## 5. Acquired data (actual counts)

| Source | Records | Status | Evidence |
|---|---|---|---|
| UCI Metro Interstate Traffic | **48,204 rows** | success | `data/manifests/uci_metro_traffic.manifest.json` |
| Open-Meteo archive (Minneapolis) | **52,560 rows** | success | `data/manifests/open_meteo_archive.manifest.json` |
| NYC TLC yellow taxi 2024-01 | **2,964,624 rows**, 19 columns | success | `data/manifests/nyc_tlc_trips.manifest.json` |
| KITTI object labels | **7,481 label files**, 51,865 objects | metadata only, no images | `data/manifests/kitti_object_detection.manifest.json` |

Cross-source inventory: `outputs/reports/source_inventory.json` lists **4
sources**. The earlier defect in which a partial ingestion run rebuilt the
inventory from one invocation only is fixed and the inventory was rebuilt
without re-downloading.

## 6. Tests

| Command | Result |
|---|---|
| `scripts/80_run_tests.ps1` → unit | **85 passed** (5.46 s, 0 skipped), JUnit XML at `evidence/_tests/unit_tests.xml` (2026-12-17) |
| `scripts/80_run_tests.ps1` → integration | **52 passed, 0 skipped** (95.16 s), JUnit XML at `evidence/_tests/integration_tests.xml` (2026-12-17) |
| `python -m compileall -q src tests scripts` | exit 0 (verified 2026-12-17) |
| Dashboard live check | launcher preflight passed; `http://127.0.0.1:8501/_stcore/health` HTTP 200 `ok`; all five pages rendered in AppTest and headless-browser captures |

The storage phase executed a real Spark 4.3.0 read/write against HDFS (see
`evidence/AC02/spark_access.json`). The full Spark batch and benchmark ran
(AC03/AC05/AC06). The Kafka/Flink replay, side-topic routing, savepoint recovery,
and HDFS staging read-back are verified for AC04. T07 product publication,
contract validation, and independent HDFS read-back are verified for AC07
(`evidence/AC07/`, 4/4 products passed). The AC08 idempotent ingestion rerun
was executed twice and passed (`evidence/AC08/rerun/`), with two storage restart
cycles preserving all four products. T09 dashboard execution, testing, real
launch and screenshot capture are verified for AC09 (`evidence/AC09/`, report
14/14 checks true, 17 dashboard unit + 21 dashboard integration/UI tests).

## 7. Requirement status (T01–T09)

| Task | Status | Reason |
|---|---|---|
| **T01** Multi-source ingestion | **COMPLETED** | All four sources acquired and re-ingested in one verified run (`evidence/AC01/acquisition.log`, 4 sources, 0 failures); manifests with schemas and hashes plus a 4-source inventory are in `evidence/AC01/`. KITTI is label-only by documented design. |
| **T02** Distributed storage | **COMPLETED** | HDFS 3.5.0 started with one NameNode and exactly three DataNodes; replication 3; `fsck` HEALTHY; text round-trip byte-identical; Spark 4.3.0 read `/raw` and wrote/read-back Snappy Parquet under `/silver` with `Live_repl=3` on every block (`evidence/AC02/`). |
| **T03** Spark transformations | **COMPLETED** | Full product-mode batch `scripts/30_run_batch.ps1 -Mode full` finished with exit code 0 (application `app-20261216003712-0005`, 877.782 s). UCI `48,204 = 40,565 accepted + 10 quarantined + 7,629 duplicates`; TLC `2,964,624 = 2,926,120 accepted + 38,371 quarantined + 133 duplicates` (≥1M target met); weather `52,560 = 52,560 valid + 0 invalid`; hourly = features = `40,565`; TLC daily-zone `6,947`. Independent Spark read-back verified 14/14 HDFS Parquet paths with exact counts; all `fsck` paths HEALTHY with average replication 3.0. Evidence in `evidence/AC03/` and `outputs/reports/`. |
| **T04** Kafka/Flink streaming | **COMPLETED** | Real Kafka 4.4.0 + PyFlink 1.20.5 event-time job processed 13,000 contributing events from 13,000 genuine Silver observations plus labelled tests; final 13,000-row materialization, 5 invalid, 2 duplicate, 1 late, 1 explicitly buffered open-tail event; savepoint outage/resume test passed; HDFS staging read-back SHA-256 matched. Evidence in `evidence/AC04/` and reports in `docs/STREAMING_*_REPORT.md`. |
| **T05** Data quality | **COMPLETED** | Real pipeline quality report and lineage were produced by the Spark batch (`outputs/reports/quality_report.json`, `lineage.json`, copied to `evidence/AC03/`) with both UCI and TLC reconciliation passed; boundary unit tests pass. `python -m src.quality.acceptance` marks AC05 verified. |
| **T06** Performance experiments | **COMPLETED** | `scripts/40_run_benchmark.ps1` completed: 4 strategies × 3 measured runs + 1 warm-up (`bench-20261216T003223Z`, 238,959 rows). Median times: CSV 0.479 s vs Parquet 0.205 s; unpartitioned 0.206 s vs partitioned 0.203 s. Evidence in `outputs/benchmarks/` and `evidence/AC06/`. |
| **T07** Products | **COMPLETED** | `scripts/70_publish_products.ps1` published and independently read back all four official products from HDFS: `traffic_hourly_v1` (40,565 rows), `traffic_features_v1` (40,565), `road_image_manifest_v1` (7,481 metadata-only rows, 51,865 objects), `traffic_window_metrics_v1` (13,000 rows; bytes equal preserved T04 staging). Full-row contracts passed (0 failures), business checks 15/15, 19/19, 23/23, 24/24; fresh-download PyArrow read-back 4/4 passed; idempotent reruns recorded `unchanged_existing_identical`; HDFS fsck HEALTHY. Evidence in `evidence/AC07/`; catalogue `outputs/products/product_catalog.json`, `docs/DATA_PRODUCT_CATALOGUE.md`, `docs/DATA_PRODUCTS.md`. |
| **T08** Deployment/reproducibility | **COMPLETED** | Compose configuration validates; six runtime images are present; two HDFS shutdown/startup cycles passed with 3/3 DataNodes and byte-identical smoke read-back; all seven volumes and four products persisted. Two idempotent ingestion reruns passed (`evidence/AC08/rerun/`, `run_count=2`) with sources reused, manifests stable, and all four products byte-identical. Heavy Spark/Flink profile startup was **BLOCKED** by the 1.5 GiB host RAM guard (0.88 GiB observed) and is not claimed as rerun. |
| **T09** Visualisation | **COMPLETED** | Modular five-page Streamlit dashboard (`src/visualisation/dashboard.py`) reads verified local read-back products and recorded reports only. Launched via `scripts/90_run_dashboard.ps1` at `http://127.0.0.1:8501` with preflight pass and health HTTP 200; five pages rendered in AppTest and captured as real PNGs (`evidence/AC09/dashboard.png`, `page_*.png`). Field-level trace `docs/VISUALISATION_SOURCE_TRACE.md` (22 entries) matches in-dashboard trace panels. Streaming labelled Historical Kafka/Flink Event Replay with at-least-once boundary; KITTI metadata-only disclosed. 85 unit + 52 integration tests passed (17 + 21 dashboard tests); `dashboard_test_report.json` 14/14 checks true. |

## 8. Acceptance criteria status (AC01–AC09)

| AC | Task | Status | Gap / evidence |
|---|---|---|---|
| **AC01** | T01 | **COMPLETED** | `evidence/AC01/` holds the acquisition log, all four manifests, and the 4-source inventory. KITTI image pixels remain unavailable by design. |
| **AC02** | T02 | **COMPLETED** | `evidence/AC02/` holds the DFS report (3 live DataNodes, 2.95 TB configured), replication configuration, `fsck`, zone listing, byte-identical read/write proof, Spark read/write result, block locations, Docker status, disk before/after, and logs. |
| **AC03** | T03 | **COMPLETED** | Full run evidence in `evidence/AC03/`: `spark_batch_summary.json`, `batch_run_summary.json`, `spark_submit.log`, `batch_full_script.log`, `resource_samples.csv`, `hdfs_output_listing.txt`, `hdfs_output_sizes.txt`, `hdfs_output_fsck.txt`, `hdfs_readback_verification.json`, 5 SQL CSV/SQL/plan sets, and 200-row samples. Reconciliation and independent read-back all passed. |
| **AC04** | T04 | **COMPLETED** | `evidence/AC04/streaming_summary.json` (`status=verified`) plus read-back, Parquet, side-topic JSONL, offsets, checkpoint/savepoint, recovery, environment, and HDFS staging SHA-256 artifacts. `src.quality.acceptance` marks AC04 verified. |
| **AC05** | T05 | **COMPLETED** | Quality report and lineage from the real Spark batch; UCI/TLC reconciliation passed; boundary tests pass; `evidence/AC05/` contains copies. |
| **AC06** | T06 | **COMPLETED** | Benchmark report with 4 strategies × 3 measured runs, warm-up exclusion, plans, CSVs, and `evidence/AC06/`. |
| **AC07** | T07 | **COMPLETED** | `evidence/AC07/product_readback_verification.json`: all four official products passed independent fresh-HDFS-download + PyArrow read-back (`all_passed=true`, 4/4), full-row contract validation 0 failed rows, per-product business checks passed, schemas/checksums/lineage/KITTI limitations/reports/catalogue complete, repeated publication idempotent with no overwrite, staging and batch outputs preserved, HDFS listing + fsck HEALTHY. `acceptance.py` now requires this actual read-back evidence. |
| **AC08** | T08 | **COMPLETED** | Recovery evidence (`evidence/AC08/recovery/`) passed. Two idempotent ingestion reruns (`run01`, `run02`) exited 0 with source files unchanged, manifests stable, all four products preserved byte-identically, staging/catalogue unchanged, HDFS HEALTHY (3 DataNodes, 0 missing/corrupt), and a read-only publication idempotency check passed without `--replace-existing`. Two storage restart cycles also preserved the products. `acceptance.py` now requires the rerun summary and marks AC08 verified. |
| **AC09** | T09 | **COMPLETED** | `evidence/AC09/` holds five real PNG screenshots from the running dashboard (`dashboard.png` Overview + four `page_*.png`), `dashboard_test_report.json` (14/14 checks true: startup preflight, health HTTP 200, root HTTP 200, readable screenshots, unit/integration tests passed, 4-product contract checks, trace doc, source mapping), `dashboard_startup.log`, `README.md`, `visualisation_sources.md`; `docs/VISUALISATION_SOURCE_TRACE.md` covers 22 visualisation entries; 85 unit + 52 integration tests passed, including 38 dashboard tests. |

Machine-readable matrix after the 2026-12-17 T09/AC09 verification
(`evidence/acceptance_matrix.json` and `docs/acceptance_matrix.json`, produced by
`python -m src.quality.acceptance`): **9 verified (AC01–AC09), 0 partial, 0
pending** (exit 0). The matrix refuses to mark a criterion verified when its
artifacts are absent; AC07 verification specifically requires the independent
HDFS read-back evidence and HDFS listing containing all four paths, and AC09
now requires the PNG screenshot, five readable page captures, passing
dashboard test report, startup log with preflight/local bind URL, source trace
document, and updated source mapping.

## 9. Blockers

| Blocker | Effect |
|---|---|
| **Gitee push needs credentials + approval** | No commit or push has been made. The project directory is `04-projects/231091015/`. |
| **KITTI images require registration + ~12 GB** | Only label metadata is available; `road_image_manifest_v1` is contract-compliant metadata-only (`image_available=false`, null size/sha256) and is **not blocked** (`evidence/AC07/kitti_limitations.json`). |
| **Docker Hub unreachable** | Mitigated: images are built from official Apache binaries; documented in `docs/DECISIONS.md` and `docs/ENVIRONMENT_REPORT.md`. |
| **Heavy reruns blocked** | Spark batch and Kafka/Flink streaming were not rerun in the AC08 phase because host available RAM was 0.88 GiB, below the 1.5 GiB guard. Existing verified batch/streaming/recovery evidence is preserved and labelled as prior execution, not as a new run. |
| **Dashboard execution** | **Resolved for T09/AC09:** dashboard was launched locally on `127.0.0.1:8501`, tested, and captured in `evidence/AC09/`; all five pages use verified artifacts only. |

## 10. Remaining tasks in priority order

1. ~~Start storage (`20_start_storage.ps1`) and verify AC02.~~ **Done**.
2. ~~Run the full Spark batch (`30_run_batch.ps1 -Mode full`) and verify
   reconciliation, ≥1M distinct TLC records, hourly/feature equality, 5 SQL
   outputs, quality, lineage, and independent HDFS Parquet read-back.~~ **Done**
   on 2026-12-16 (exit 0, `app-20261216003712-0005`).
3. ~~Run both benchmark experiments with warm-up + 3 measured runs
   (`40_run_benchmark.ps1`).~~ **Done**; Spark worker/master were then stopped
   gracefully via `45_stop_batch.ps1`, leaving HDFS/DataNodes running.
4. ~~Start streaming, replay ≥10,000 genuine events plus injections, run the
   savepoint/outage/resume test, materialize metrics and HDFS staging, and
   build the verified AC04 summary (`50`–`65`).~~ **Done** on 2026-12-16;
   Kafka/Flink were then stopped, leaving HDFS running and all volumes
   preserved.
5. ~~Run the idempotent ingestion rerun (`scripts/58_rerun_idempotency.ps1`)
   and deployment restart cycles to complete AC08.~~ **Done** on 2026-12-17;
   two reruns and two restart cycles passed, all products preserved.
6. ~~Publish and read back the four products (`scripts/70_publish_products.ps1`,
   T07/AC07).~~ **Done** on 2026-12-16; 4/4 products verified and
   catalogued, repeated run idempotent, batch/staging outputs preserved.
7. ~~Run T07 integration tests and collect the acceptance matrix/evidence
   (`80`, `90`).~~ **Done** for T07: 68 unit + 31 integration passed, 0 skipped;
   acceptance **8 verified (AC01–AC08), 1 partial (AC09), 0 pending**. Rerun
   final `80`/`90` after the T09 dashboard.
8. ~~Start the dashboard, run dashboard tests, and capture real screenshots and
   source trace (T09/AC09).~~ **Done** on 2026-12-17; AC09 verified, 9/9
   acceptance criteria.
9. Prepare submission and push to the Gitee fork only after student approval;
   the project directory is already `04-projects/231091015/`.

## 11. Recommended next phase

**Submission and demo rehearsal.** All nine tasks T01–T09 and all nine acceptance
criteria AC01–AC09 are verified (9/9, 0 partial, 0 pending). Remaining actions
are human steps: review `git status`, create the personal Gitee fork, copy
`04-projects/231091015/`, commit and push only after approval, and rehearse the
live dashboard demo (`scripts/90_run_dashboard.ps1`) using the evidence in
`evidence/AC09/`. Heavy Spark/Flink reruns remain **BLOCKED** by the 1.5 GiB host
RAM guard; their prior verified evidence is preserved.

## 12. Professionalization and cleanup pass (2026-12-16)

The project was audited for final university submission without re-running the
heavy distributed phases and without changing verified AC01–AC07 behavior:

- Official identity standardized to **Smart City Traffic Data Platform**
  (`SCTP`), subtitle *"A Distributed Big Data Platform for Traffic Analytics
  and Real-Time Stream Processing."*, Student ID `231091015`, repository
  `course-bigdata-analytics`, submission directory `04-projects/231091015/`.
  `configs/pipeline.yaml` no longer contains a pending student ID.
- Added submission documentation: `docs/PROJECT_IDENTITY.md`,
  `docs/CLEANUP_AUDIT.md`, `docs/FILE_NAMING_STANDARD.md`,
  `docs/PROJECT_STRUCTURE.md`; rewrote `README.md` with the 21 required
  sections; updated this file, `docs/TASK_TRACEABILITY.md`,
  `docs/EVIDENCE_INDEX.md`, `docs/DASHBOARD_GUIDE.md`, and
  `docs/SUBMISSION_CHECKLIST.md`.
- Dashboard identity (page title `Smart City Traffic Data Platform`, brand
  `SCTP`, subtitle `Distributed Traffic Analytics and Streaming Platform`) is
  documented in `docs/DASHBOARD_GUIDE.md`; T09 was **not** implemented or
  started and `evidence/AC09/dashboard.png` remains pending.
- Safe cleanup removed only proven-unnecessary items: the unreferenced duplicate
  `outputs/logs/verify_hdfs_outputs.py` (identical to preserved
  `evidence/AC03/hdfs_readback_verification.py`), the empty unused
  `src/analytics/` package, and the empty directories `notebooks/`,
  `data/local/`, `evidence/AC03/samples_run3/`. No published product, HDFS data,
  evidence mirror, contract, script, or Docker volume was touched.
- One broken evidence reference was fixed (`evidence/AC09/visualisation_sources.md`
  now points to `evidence/AC08/recovery/09_duplicate_resend.txt`).
- At the time of this cleanup pass, acceptance was **7 verified (AC01–AC07),
  2 partial (AC08, AC09), 0 pending**. T08 idempotent rerun and T09 dashboard
  capture were not started then; full details, counts, and verification commands
  are in `docs/CLEANUP_AUDIT.md`. The subsequent AC08 completion is recorded in
  section 13.

## 13. AC08 completion — idempotent rerun and deployment verification (2026-12-17)

- **Baseline.** Captured 15 baseline artifacts under
  `evidence/AC08/rerun/before/` at `2026-12-16T12:37:42Z`, including Git/Docker
  state, three DataNodes, replication 3, product listings/checksums/counts/
  metadata/read-back/contracts, source and manifest integrity, acceptance
  matrix, and resource preflight. Baseline host available RAM was **0.88 GiB**
  and free disk **18.29 GiB**.
- **Idempotent reruns.** Executed `scripts/58_rerun_idempotency.ps1` twice.
  `run01` (12:41:13–12:44:09 UTC) and `run02` (12:44:25–12:47:26 UTC) both
  exited 0. All four sources were reused (UCI ZIP, TLC Parquet, KITTI labels,
  Open-Meteo archive `response_status=reused`); source bytes were unchanged
  before/after and across runs. The optional KITTI devkit was not retried after
  the prior manifest recorded it unavailable.
- **Manifests and provenance.** Manifest JSON bytes changed only because
  retrieval/profiling timestamps were regenerated; stable fields and every
  recorded source-file hash were unchanged, and the inventory stayed at four
  sources.
- **Product integrity.** Both runs preserved all four products byte-identically:
  file lists, dataset SHA-256, row counts, schemas, metadata, independent
  Parquet read-back, contract validation (0 failed rows), and business checks
  (`traffic_hourly_v1` 15/15, `traffic_features_v1` 19/19,
  `road_image_manifest_v1` 23/23, `traffic_window_metrics_v1` 24/24).
  `/gold/products` `fsck` was HEALTHY with 48 files, average replication 3.0,
  three live DataNodes, and 0 missing/corrupt blocks. Staging SHA-256 remained
  `b94a30c8...4594bb`; catalogue and Bronze checksums were unchanged.
- **Publication idempotency.** Read-only check returned
  `unchanged_existing_identical` for identical incoming products, raised
  `PublicationConflictError` for a synthetic difference without replacement,
  recorded `archive_existing_and_replace` as a non-executed decision, and used
  no HDFS writes or `--replace-existing`.
- **Deployment restart cycles.** Compose configuration with all profiles
  validated (exit 0); six images were present. `scripts/99_stop_all.ps1` and
  `scripts/20_start_storage.ps1 -SkipDatasetUpload -SkipSparkSmoke` were run
  twice. Both cycles stopped all containers while preserving all seven named
  volumes, restarted HDFS with 3/3 DataNodes and byte-identical smoke read-back,
  and preserved all four products against the baseline
  (`cycle1_comparison.json`, `cycle2_comparison.json`).
- **Status labels.** 9 checks **EXECUTED AND VERIFIED**, 1
  **CONFIGURATION VERIFIED ONLY** (profile/memory semantics), 2 **BLOCKED**
  (Spark batch and Kafka/Flink startup, host RAM below 1.5 GiB), and 2
  **NOT EXECUTED** (dashboard/T09 and full image rebuild).
- **Acceptance at AC08 completion.** `python -m src.quality.acceptance` reported
  **8 verified (AC01–AC08), 1 partial (AC09), 0 pending** at that point.
  Evidence: `evidence/AC08/rerun/idempotency_summary.json`,
  `before_vs_final_comparison.json`, `publication_idempotency_check.json`, and
  `deployment/deployment_verification.json`. Reports:
  `docs/REPRODUCIBILITY_REPORT.md`, `docs/DEPLOYMENT_GUIDE.md`.

## 14. T09 / AC09 completion — dashboard implementation, tests, live run and capture (2026-12-17)

- **Implementation.** Replaced the earlier eight-tab prototype with a modular
  dashboard: `src/visualisation/dashboard.py` (five pages: Overview; Traffic
  Analytics; Streaming Analytics; Data Products; Quality & Performance),
  `src/visualisation/app.py` compatibility wrapper, `components/{layout,charts}.py`
  and `data/{repository,transforms,source_trace,preflight_cli}.py`. Official
  identity is fixed as page title `Smart City Traffic Data Platform`, brand
  `SCTP`, subtitle `Distributed Traffic Analytics and Streaming Platform`,
  Student ID `231091015`.
- **Source validation.** `repository.load_product_dataset()` loads the verified
  local read-back copies under `evidence/AC07/readback_copies/<product>/`,
  verifies per-file SHA-256 against `outputs/products/product_catalog.json`,
  compares observed row count with catalog `record_count`, checks schema
  columns against `contracts/<product>.schema.json`, and runs full-row
  `validate_rows`. Missing or invalid sources raise `DashboardDataError` and
  render an explicit error panel instead of charts. All product/KPI/chart
  values come from actual artifacts; no synthetic series or hard-coded business
  metrics.
- **Traceability.** `src/visualisation/data/source_trace.py` is the single
  source of truth for 22 field-level entries and generates
  `docs/VISUALISATION_SOURCE_TRACE.md`; every page renders the matching
  **Data source & traceability** section and figure source captions. Streaming
  is labelled **Historical Kafka/Flink Event Replay** with an **at-least-once**
  Kafka sink guarantee and last-verified recorded recovery status (never
  LIVE/RUNNING or exactly-once); KITTI is disclosed as metadata-only (7,481
  labels, `image_available=false`, 0 images, sizes/SHA-256 unavailable, no
  fabricated previews); `tlc_daily_zone_v1` is shown only as additional
  analytics; Spark SQL Q1–Q5 keep TLC semantics separate from I-94 traffic.
- **Launchers and capture.** Added `scripts/90_run_dashboard.ps1` (data
  preflight, bind `127.0.0.1`, `-Port`, `-PreflightOnly`),
  `scripts/95_start_dashboard.ps1` alias, `scripts/92_capture_dashboard.py`
  (headless Chrome/Edge DevTools screenshot) and `.streamlit/config.toml`.
  Dashboard uses existing `.venv` packages only (Streamlit 1.41.1, Plotly
  5.24.1, pandas 2.2.3, PyArrow 18.1.0); no new packages installed.
- **Tests.** Added `tests/unit/test_dashboard_data.py` (17 tests: artifact
  reader errors, transforms, missing files/columns, source trace coverage and
  disclosures), `tests/integration/test_dashboard_artifacts.py` and
  `tests/integration/test_dashboard_ui.py` (21 dashboard integration/UI tests:
  preflight, exact four products + additional dataset, full validation, schema,
  trace document equality, lineage, quality reconciliation, replay and
  at-least-once labels, recovery evidence, KITTI disclosure, train/test split,
  exact benchmark/SQL values, AppTest rendering of all five pages, launcher
  preflight). Final run: **85 unit + 52 integration passed, 0 skipped**;
  `compileall -q src tests scripts` exit 0.
- **Live launch and resources.** Launched via `scripts/90_run_dashboard.ps1`;
  preflight passed (`Dashboard data preflight passed: all required sources are
  present.`); Streamlit bound only to `127.0.0.1:8501`;
  `http://127.0.0.1:8501/_stcore/health` returned HTTP 200 `ok`; root returned
  HTTP 200. Streamlit process measured ~22–30 MiB working set / ~430 MiB private
  memory; host free RAM ~0.7–1.0 GiB; free disk ~16–17 GiB (above 8 GiB guard).
  No Spark/Kafka/Flink/HDFS service was started by the dashboard.
- **Evidence.** Captured real PNG screenshots from the running app:
  `evidence/AC09/dashboard.png` (1600×1250 Overview) and
  `page_traffic_analytics.png`, `page_streaming_analytics.png`,
  `page_data_products.png`, `page_quality_performance.png`. Wrote
  `evidence/AC09/dashboard_test_report.json` (14/14 checks true),
  `evidence/AC09/dashboard_startup.log`, updated `evidence/AC09/README.md` and
  `evidence/AC09/visualisation_sources.md`.
- **Acceptance.** `src/quality/acceptance.py::check_visualisation` now requires
  the PNG signature, five readable screenshots, passing dashboard test report,
  startup log with preflight and local URL, source trace document, and updated
  source mapping. `python -m src.quality.acceptance` refreshed both matrices to
  **9 verified (AC01–AC09), 0 partial, 0 pending**, exit 0. No commit or push
  was made; AC01–AC08 products/evidence/volumes remain preserved.
