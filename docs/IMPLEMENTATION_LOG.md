# Implementation Log

Chronological record of what was actually done on the host. Later entries are
added as the pipeline is executed; this file is not a plan.

> Historical note: entries before 2026-12-16 mention the earlier temporary
> directory `_student-id-pending/`, which was renamed to
> `04-projects/231091015/` on 2026-12-15. Current official identity is **Smart
> City Traffic Data Platform (SCTP)**, Student ID `231091015`; see
> `docs/PROJECT_IDENTITY.md`.

## 2026-12-14 — Environment and specification

- Inspected host: Windows 11 build 26200, i5-8350U, 8 logical CPUs, 7.92 GiB RAM,
  ~30.8 GiB free on C:.
- Verified Git 2.45.1 and Python 3.12.6.
- Confirmed WSL2 and the `docker-desktop` distro are present.
- Started Docker Desktop; engine 29.9.3, Compose v5.7.1, linux/overlayfs.
- Measured Docker VM: 8 CPUs, 4,063,928,320 bytes memory (~3.78 GiB).
- Observed two unrelated images (~2.09 GB); left untouched.

## 2026-12-14 — Course materials

- Cloned `course-bigdata-analytics` (depth 1, 647 files) into
  `_course_reference` for reading only.
- Read the final-project specification, submission README, reference compose,
  runbook, contracts, interfaces, sources, component design, traceability, and
  performance protocol.
- Confirmed dataset endpoints: UCI ZIP, TLC 2024-01 Parquet (~48 MB), KITTI
  labels (~5 MB), Open-Meteo API for Minneapolis.

## 2026-12-14 — Project scaffold

- Created a second clone for the student project and the directory
  `04-projects/_student-id-pending/` (temporary because no student ID exists).
- Created `src/configs/contracts/deployment/docs/scripts/sql/tests/notebooks/
  data/outputs/evidence` and AC01–AC09 evidence folders.
- Wrote configuration (`configs/pipeline.yaml`), `.gitignore`, `.env.example`,
  and `requirements.txt`.
- Created host venv and installed pinned dependencies. The first install was
  terminated by a 10-minute timeout mid-way; re-ran the missing packages
  (`pandas==2.2.3`, `streamlit==1.41.1`) successfully.

## 2026-12-14 — Implementation

- `src/common`: config, JSON logging, manifests/hashing, bounded download with
  8 GiB guard, Docker helpers, IO guards.
- `src/ingestion`: UCI, Open-Meteo, TLC, KITTI adapters plus inventory builder.
- `src/batch`: PySpark pipeline (validation, quarantine, dedupe, hourly,
  features, TLC distinct count, weather Silver, five SQL analyses, quality and
  lineage) and controlled benchmark.
- `src/streaming`: keyed replay producer with labelled test cases, PyFlink
  validation + dedupe + event-time windows + side outputs, Kafka read-back
  materializer.
- `src/quality`: dependency-free rule catalogue, acceptance matrix builder.
- `src/products`: JSON-contract validator and product publisher.
- `src/visualisation`: eight-tab Streamlit/Plotly dashboard reading only real
  artifacts.
- `deployment`: Hadoop 3.5.0 config, PyFlink 1.20.5 image, Streamlit image.
- `compose.yaml` + `compose.lowmem.yaml`: profiles, caps, health checks.
- `scripts/00–99`: operator runbook with evidence capture.
- `tests`: 34 unit tests, integration artifact tests.
- `contracts`: four JSON Schemas.

## 2026-12-14 — Automated tests

- `pytest tests/unit`: **34 passed**.
- One initial failure (`Config.path` shadowed by an attribute) was fixed by
  renaming the attribute to `source_path`.
- One Spark analysis bug (non-aggregated `source_id` in `build_hourly`) was fixed
  by using literals.

## 2026-12-14 — Data acquisition

- Executed `scripts/10_acquire_data.ps1`; results and hashes are recorded in
  `data/manifests/` and `evidence/AC01/`.
- **Observed outcome:** see `docs/PROGRESS.md` and `outputs/reports/source_inventory.json`.

## 2026-12-15 — Container image strategy and base image fix

- Confirmed Docker Hub is unreachable and registry mirrors throttle blobs to
  40–140 KiB/s; abandoned `docker pull` in favour of local builds from official
  Apache binary distributions on the local `ubuntu:22.04` image.
- Added `deployment/base/Dockerfile` (OpenJDK 17.0.21.1 + Python 3.10.12 + tini
  + curl + netcat) and per-engine Dockerfiles for Hadoop 3.5.0, Spark 4.3.0,
  Kafka 4.4.0, Flink 1.20.5 (PyFlink + Kafka connector), and the dashboard.
- **Build failure:** the first `docker build` of the base image ended with
  `E: Package 'less' has no installation candidate` and `E: Unable to locate
  package 'tini'`.
- **Root cause (reproduced, not guessed):** the Dockerfile pointed APT at
  `https://mirrors.tuna.tsinghua.edu.cn/ubuntu` *before* `ca-certificates` was
  installed. Every `InRelease` fetch failed with `Certificate verification
  failed ... No system certificates available`, so APT fell back to an empty
  index and could not resolve `less` (main) or `tini` (universe). The host
  Ubuntu 22.04 sources and components were correct.
- **Fix:** use the mirror over plain HTTP for the bootstrap layer; package
  verification (GPG signatures on `InRelease`) remains enabled. Rebuilt with
  full output captured to `evidence/_environment/base_image_build.log`.
- Verified base image `sctp/base-jre17:1.0`: 470 MB,
  `openjdk 17.0.21.1 2026-11-17`, `Python 3.10.12`, `/usr/bin/tini` present.
- Added `scripts/05_build_images.ps1` (replaces the pull script) and switched
  `compose.yaml` services to the locally built tags. `docker compose config`
  validates with all four profiles.

## 2026-12-15 — Source inventory defect found and fixed

- The audit found `outputs/reports/source_inventory.json` listing only 2 of 4
  sources (`nyc_tlc_trips`, `kitti_object_detection`). Cause: the inventory was
  rebuilt only from the manifests produced by the current invocation, so the
  later `--sources tlc,kitti` rerun dropped UCI and Open-Meteo.
- Fixed `src/ingestion/run_ingestion.py` to merge every existing
  `*.manifest.json` in the manifest directory, with fresh results taking
  priority, and added a `--inventory-only` mode.
- Rebuilt the inventory without re-downloading: 4 sources — UCI 48,204;
  Open-Meteo 52,560; TLC 2,964,624; KITTI 7,481 labels (metadata only).

## 2026-12-15 — Audit test run

- `pytest tests/unit`: **37 passed** in 1.88 s (34 original + 3 inventory
  regression tests).
- `pytest tests/integration`: **2 passed, 10 skipped** (skips are explicit
  guards for artifacts that do not exist yet).
- `python -m compileall src tests`: exit 0.
- Re-ran `scripts/10_acquire_data.ps1` end to end: 4 sources, 0 failures, same
  counts (48,204 / 52,560 / 2,964,624 / 7,481 labels). Output saved to
  `evidence/AC01/acquisition.log`.
- **Script defect found and fixed:** the script still contained the old
  `Invoke-Host` acquisition call, so the ingestion ran twice and the evidence
  message pointed at `evidence/AC04`. Removed the duplicate call and corrected
  the message; the second run executed once and wrote clean AC01 evidence.
- No HDFS, Spark, Kafka, or Flink service has been started yet; no batch,
  benchmark, streaming, product, or dashboard artifacts exist.

## 2026-12-15 — Script audit fixes (no pipeline executed yet)

- `scripts/10_acquire_data.ps1` contained a leftover `Invoke-Host` acquisition
  call, so ingestion ran twice per invocation; removed, and the evidence message
  now points at AC01 instead of AC04.
- Wrong evidence-folder messages corrected in `00_env_check.ps1` (writes
  `_environment`), `55_replay_streaming.ps1` (AC04), `60_materialize_streaming.ps1`
  (AC04), and `70_publish_products.ps1` (AC07).
- Replaced `Tee-Object` evidence writers in `05_build_images.ps1`,
  `50_start_streaming.ps1`, and `55_replay_streaming.ps1`: Windows PowerShell 5.1
  `Tee-Object -Append` writes UTF-16 into UTF-8 log files. Evidence is now
  written with explicit `Set-Content/Add-Content -Encoding utf8`.
- `50_start_streaming.ps1` now fails loudly if a topic cannot be created or the
  Flink job list cannot be read, instead of silently continuing.
- **JSON BOM bug:** PowerShell 5.1 `Set-Content -Encoding utf8` writes a UTF-8
  BOM, and Python `json.load(..., encoding="utf-8")` rejects it. `docs/environment.json`
  and `outputs/reports/spark_master_status.json` were affected. Added
  `Write-Utf8NoBom` to `scripts/_common.ps1` and switched both writers; the
  environment snapshot was regenerated and now parses.

## 2026-12-15 — First full engine build: Flink mirror failure

- `scripts/05_build_images.ps1` built the base, Hadoop, Spark, and Kafka images
  successfully with full output in `evidence/_environment/image_build.log`.
- The Flink step failed at the first tarball fetch:
  `curl: (35) ... unexpected eof while reading` from
  `mirrors.huaweicloud.com`. The same URL answered a 1 MiB range request in
  0.6 s from the host, so this was a transient TLS reset rather than a dead
  mirror; `archive.apache.org` timed out after 45 s and the Aliyun mirror
  returns 404 for Flink 1.20.5.
- Fix: pin the build to HTTP/1.1, add `--retry-all-errors` and a longer timeout
  in `deployment/flink/Dockerfile`, and add `-Only <labels>` to the build script
  so the remaining images can be rebuilt without re-exporting the finished ones.
- Second Flink failure: the tarball and all Python packages downloaded and
  installed successfully, but the verification line `pyflink.__version__`
  raised `AttributeError` because the `pyflink` package does not export that
  attribute. Replaced the check with `importlib.metadata.version("apache-flink")`.
- Kafka entrypoint corrected: with static `controller.quorum.voters` the KRaft
  format must not use `--standalone`; the fallback order was reversed so the
  first attempt no longer fails by design.
- `scripts/58_rerun_idempotency.ps1` now compares **source file hashes** before
  and after the rerun and fails if bytes changed; manifest hashes are expected
  to change because retrieval timestamps are refreshed.

## 2026-12-15 — All six images built in one clean run

- Ran `scripts/05_build_images.ps1` with no filter. Exit code 0.
- `evidence/_environment/image_build.log`: 49,009 bytes, 592 lines, no `ERROR`,
  `did not complete`, or `failed to solve` entries.
- Images produced and re-verified after the run:

  | Image | Size | Smoke check |
  |---|---|---|
  | `sctp/base-jre17:1.0` | 470 MB | Java 17.0.21.1, Python 3.10.12, `tini` |
  | `sctp/hadoop:3.5.0` | 2.41 GB | `hdfs version` → 3.5.0 |
  | `sctp/spark:4.3.0` | 1.66 GB | `spark-submit --version` → 4.3.0 / Scala 2.13.18 |
  | `sctp/kafka:4.4.0` | 747 MB | `kafka-topics.sh --version` → 4.4.0 |
  | `sctp/flink:1.20.5` | 2.58 GB | `flink --version` → 1.20.5; PyFlink 1.20.5; connector jar 5,602,516 B |
  | `sctp/dashboard:1.0` | 1.28 GB | Streamlit 1.41.1, Plotly 5.24.1, pandas 2.2.3, pyarrow 18.1.0 |
- Kafka broker smoke test: `docker run -d sctp/kafka:4.4.0` reached
  `Kafka Server started` in `evidence/_environment/kafka_smoke.log`; the
  previous `--standalone` / static-voter conflict no longer appears. The
  container was stopped and removed afterwards.
- Disk after the rebuild: **8.97 GiB** free. The stack is intact but headroom is
  limited; HDFS data should be pruned between phases.

## 2026-12-15 — Student directory migrated to the real ID

- Confirmed `04-projects/231091015/` did not exist and the only candidate was
  `04-projects/_student-id-pending/`.
- `git status` showed the project as untracked; Git itself has no recorded path
  to rewrite.
- Renamed the directory with `Move-Item`; all 20 top-level entries, evidence,
  manifests, source, and Docker configuration were preserved.
- Updated the absolute `file_path` values in the four manifests under
  `data/manifests/` and the four copies under `evidence/AC01/` (only the
  directory prefix changed; counts and hashes were not touched).
- Updated README, PROGRESS, PROJECT_PLAN, RISK_REGISTER, SUBMISSION_CHECKLIST,
  and DECISIONS to the new path. No operator script hard-codes the directory
  name: `_common.ps1` derives `ProjectRoot` from `$PSScriptRoot`.
- The instructor reference under `_course_reference/` was not modified.

## 2026-12-15 — HDFS storage brought up and AC02 verified

- Ran `scripts/20_start_storage.ps1 -SkipDatasetUpload`. Added the switch so
  the storage phase does not upload the source datasets or the NYC TLC Parquet;
  the batch phase owns that upload.
- Started one NameNode and exactly three DataNodes from `sctp/hadoop:3.5.0`
  with the low-memory caps (512m + 3×300m). The NameNode became active and
  `dfsadmin -report` showed `Live datanodes (3)`, 2.95 TB configured, 2.74 TB
  remaining.
- Created `/raw /bronze /silver /gold` plus the per-source and Gold
  subdirectories.
- Uploaded a 56-byte text fixture to `/raw/smoke/hello_sctp.txt`, read it back
  with `hdfs dfs -get`, and compared SHA-256: identical. `fsck` reported
  HEALTHY, one block `Live_repl=3`.
- Added `src/storage/spark_smoke.py` and invoked it in a one-off
  `sctp/spark:4.3.0` container on the Compose network (`local[2]`, 512m driver,
  no batch profile). Spark 4.3.0 read 3 lines from `/raw`, wrote a one-row
  Snappy Parquet object to `/silver/_smoke/hello_parquet`, read it back, and
  matched the payload. Both Parquet blocks report `Live_repl=3`.
- Final whole-filesystem `fsck`: HEALTHY, 3 DataNodes, 4 files, 3 blocks,
  average replication 3.0, 0 corrupt, 0 under-replicated.
- Fixed two configuration defects found during bring-up: the Compose health
  check launched a second JVM inside the 512 MB NameNode and timed out (now it
  queries the NameNode JMX endpoint), and bind-mounting the whole Hadoop `conf`
  directory hid the image's `log4j.properties` (now only `core-site.xml` and
  `hdfs-site.xml` are mounted).
- Measured memory during verification: NameNode ~211 MiB/512 MiB, DataNodes
  ~154–161 MiB/300 MiB each; host free memory 0.61 GiB. Free disk stayed at
  8.84 GiB before and after because the datasets were not uploaded.
- Stopped the four storage containers gracefully after verification to relieve
  host memory pressure. The four `sctp-student_hdfs_*` volumes were preserved;
  no `down -v`, prune, or volume deletion was used.
- `python -m src.quality.acceptance` now reports AC02 **verified** (2/9
  verified overall). Evidence is under `evidence/AC02/`.

## 2026-12-15 — Independent data recount

Recounted the raw files without trusting the manifests:

| Source | Independent count | Manifest |
|---|---|---|
| UCI CSV data rows | 48,204 | 48,204 |
| Open-Meteo CSV data rows | 52,560 | 52,560 |
| TLC Parquet rows / columns | 2,964,624 / 19 | 2,964,624 / 19 |
| KITTI `label_2/*.txt` files | 7,481 | 7,481 |

## 2026-12-16 — Benchmark and full product-mode batch

- `scripts/40_run_benchmark.ps1` completed with exit code 0 (`bench-20261216T003223Z`).
  Four strategies each ran one warm-up and three measured runs on 238,959 rows.
  Median query times: CSV 0.479 s vs Parquet 0.205 s; unpartitioned Parquet
  0.206 s vs partitioned Parquet 0.203 s. Evidence is in `outputs/benchmarks/`
  and `evidence/AC06/`; `docs/PERFORMANCE_REPORT.md` was populated from the
  report.
- `scripts/30_run_batch.ps1 -Mode full` completed with `SCRIPT_EXIT=0`
  (application `app-20261216003712-0005`, Spark 4.3.0, elapsed 877.782 s).
  - UCI: 48,204 input = 40,565 accepted + 10 quarantined + 7,629 duplicates;
    hourly rows = feature rows = 40,565.
  - TLC: 2,964,624 input = 2,926,120 accepted/distinct + 38,371 quarantined +
    133 duplicates; distinct target ≥1,000,000 met; TLC daily-zone rows 6,947.
  - Open-Meteo: 52,560 input = 52,560 valid + 0 invalid timestamps.
  - Five Spark SQL analyses wrote CSV/SQL/plan files (`outputs/reports/sql/`).
- The `NativeCommandError` shown during orchestration was PowerShell 5.1
  reporting `docker compose up` status lines written to stderr; it did not
  indicate a failed process. The wrapper reported `SCRIPT_EXIT=0`.
- Independent Spark read-back verified 14 HDFS Parquet paths with exact counts
  (`evidence/AC03/hdfs_readback_verification.json`, all passed). Regenerated
  `hdfs_output_sizes.txt` and per-path `hdfs_output_fsck.txt`; `/silver`,
  `/gold/products`, `/gold/quality`, and `/gold/analytics` are HEALTHY with
  average replication 3.0. Saved `batch_full_script.log`, refreshed the
  200-row samples, and fixed `30_run_batch.ps1` for full-mode HDFS sizes and
  single-path `fsck` calls.
- Peak sampled container memory during the batch: Spark worker 1,330.2 MiB,
  Spark master 866.9 MiB, NameNode 410.2 MiB, DataNodes 248.1–270.8 MiB. Disk
  was 19.63 GiB before and 19.62 GiB after the batch (19.60 GiB after tests).
- Tests: `scripts/80_run_tests.ps1` exit 0; unit 49 passed; integration
  10 passed, 4 skipped (product/streaming artifact guards). `compileall` exit 0.
- Stopped only Spark worker/master gracefully via `scripts/45_stop_batch.ps1`;
  NameNode, three DataNodes, and HDFS volumes remain running/preserved.
- Acceptance matrix after this phase: 5 verified (AC01, AC02, AC03, AC05,
  AC06), 1 partial (AC09 mapping), 3 pending (AC04, AC07, AC08). Streaming,
  recovery, final product publication, and dashboard screenshot were not run
  in this turn.

## 2026-12-16 — Kafka/Flink streaming, recovery, and AC04 verified

- **Kafka retention defect fixed.** Flink's Kafka sink stamps historical
  event-time output records with old window timestamps (for example 2013).
  Kafka's default 7-day `retention.ms` had deleted historical metric records in
  an earlier attempt. All five topics are now created/updated with
  `retention.ms=-1` in `scripts/50_start_streaming.ps1` (create plus idempotent
  `kafka-configs.sh --alter --add-config retention.ms=-1`) and in
  `replay_producer.ensure_topics`. `evidence/AC04/kafka_topic_configs.txt`
  confirms `retention.ms=-1` on all five topics, and final beginning offsets are
  0 on every output topic.
- **Flink memory/checkpoint tuning.** Kept explicit JobManager/TaskManager
  memory components in `compose.lowmem.yaml` and set
  `execution.checkpointing.timeout: 300s`, `min-pause: 5s`, and
  `tolerable-failed-checkpoints: 3` after a slow checkpoint barrier during the
  heavy historical replay triggered the checkpoint failure threshold. In the
  clean run, the pre-savepoint job recorded 28 completed and 2 failed
  checkpoints while remaining RUNNING; the resumed job restored 1 savepoint and
  recorded 57 completed and 1 failed checkpoint.
- **Deterministic read-back and retention checks.** Rewrote
  `src/streaming/materialize_metrics.py` to use manual partition assignment
  (`group_id=None`, `assign`, `beginning_offsets`, `seek`, poll until two empty
  polls) instead of a transient consumer-group subscribe, avoiding
  kafka-python-ng `ValueError: Invalid file descriptor: -1`. Added
  `topic_bounds()` and evidence fields `topic_beginning_offsets`,
  `topic_end_offsets`, and `topic_retained_messages`.
  `build_streaming_summary.py` now fails unless all output-topic beginning
  offsets are 0 and retained messages equal the read-back count.
- **Script fixes.** `55_replay_streaming.ps1` now captures the offset snapshot
  through the host Kafka client (`verify_recovery snapshot`) rather than
  starting another JVM in the 640 MB Kafka container. `56_recovery_test.ps1`
  passes `--allow-small` for the 1,000-event backfill, polls duplicate-topic
  growth after the resend, and captures the checkpoint volume correctly
  (`sctp-student_flink_checkpoints` plus `docker volume inspect` JSON).
  `build_streaming_summary.py` records the current checkpoint timeout, state
  backend, storage, and restart strategy.
- **Initial replay (clean run).** Started job
  `c892b1dd9b95a1b22c1eebc4b0ba14ed` at 02:39:45 UTC. Producer replayed 12,000
  genuine HDFS Silver `/silver/uci_traffic_clean` events (offsets `[0,12000)`,
  event range `2012-10-02T15:00:00Z`..`2014-04-22T04:00:00Z`) plus 8 labelled
  injections: 12,008 acked, 0 failed, 0 retries, 24.016 s elapsed including
  Silver export. Pre-recovery drain produced 12,000 metrics rows, 5 invalid,
  1 late, 1 duplicate, and 1 buffered open-tail event; pre-recovery
  materialization verified 12,000 Parquet rows, sum `event_count` 12,000,
  sum `traffic_count_total` 39,141,686, and HDFS staging SHA-256 read-back.
- **Recovery verification passed.** `scripts/56_recovery_test.ps1` created
  savepoint `file:/opt/flink/savepoints/savepoint-c892b1-9092837b660a`
  (checkpoint volume `sctp-student_flink_checkpoints`, 28 completed checkpoints
  before savepoint), cancelled job `c892b1dd...`, stopped Kafka, and captured a
  real producer failure (exit 1, `NoBrokersAvailable`, no records produced).
  After Kafka restart, 1,000 genuine backfill events at Silver offsets
  `[12000,13000)` were acked while Flink was down (replay id
  `02c24d6b9c680d841b50b8f6`). The job resumed from the savepoint as
  `049035e1da3623744202a5f80b108105`; metrics grew from 12,000 to 13,000
  (+1,000 messages and +1,000 distinct window rows: 999 in the backfill range
  plus 1 closing the pre-recovery open tail). Re-sending genuine Silver offset
  0 (`uci-silver-9ee20f860de19278da84`, replay id
  `cef0329dfa817649907fff4d`) routed to the duplicate topic (offset 1 → 2),
  proving dedupe state survived restore. `recovery_verification.json` reports
  `passed=true`.
- **Final materialization and summary.** Final read-back: 13,000 distinct
  window rows from 13,000 metrics messages, 0 duplicate emissions observed
  collapsed (sink remains `AT_LEAST_ONCE`), invalid 5, late 1, duplicate 2,
  sum `event_count` 13,000, sum `traffic_count_total` 42,529,890, window start
  range `2012-10-02T15:00:00Z`..`2014-06-08T03:00:00Z`. Outcome reconciliation:
  13,009 produced/acked = 5 invalid + 2 duplicate + 1 late + 13,000
  contributing + 1 explicitly buffered open-tail event at
  `2014-06-08T04:00:00Z`. `evidence/AC04/streaming_summary.json` reports
  `status=verified`, `failed_checks=[]`. HDFS staging
  `/gold/staging/streaming/traffic_window_metrics_v1/traffic_window_metrics_v1.parquet`
  is 208,211 bytes with SHA-256
  `b94a30c8b280b5e2031f88a37b44d4a761d89470e6c85fe7f2aa5810994594bb` (upload
  and read-back matched). `/gold/products/*` was not touched and
  `traffic_window_metrics_v1` was not published as a T07 product.
- **Tests and acceptance.** `scripts/80_run_tests.ps1` exit 0: unit **61
  passed** (3.90 s), integration **12 passed, 2 skipped** (0.19 s);
  `compileall` exit 0. `python -m src.quality.acceptance` after AC04:
  **6 verified (AC01, AC02, AC03, AC04, AC05, AC06), 2 partial (AC08, AC09),
  1 pending (AC07)**. AC08 remains partial only because `AC08/rerun/` has not
  been produced; its recovery subset is now present and verified.
- **Resources and cleanup.** Peak sampled streaming containers: Kafka
  469.4 MiB/640 MiB, Flink JM 346.7 MiB/750 MiB, TM 637.9 MiB/1000 MiB; host
  free RAM minimum sampled 0.14 GiB after replay drain. After verification
  stopped only Kafka, Flink JobManager, and Flink TaskManager (exit 137); HDFS
  NameNode + 3 DataNodes remained running/healthy, all seven named volumes were
  preserved, disk free 19.50 GiB, host free RAM 0.61 GiB. No prune or `down -v`
  was used. Reports written: `docs/STREAMING_ARCHITECTURE.md` (updated),
  `docs/STREAMING_PROCESSING_REPORT.md`, `docs/STREAMING_RECOVERY_REPORT.md`,
  `docs/PROGRESS.md`, `docs/TASK_TRACEABILITY.md`, `docs/ENVIRONMENT_REPORT.md`,
  `evidence/AC04/README.md`.

## 2026-12-16 - T07/AC07 four-product publication and independent read-back

- **Scope and resources.** Executed only T07/AC07 with HDFS already running.
  Host free RAM was 0.81 GB before publication and 0.79-0.86 GB during/after;
  because it remained below the 1.5 GiB guard, no Spark, Kafka, or Flink
  service was started. Publication used lightweight `hdfs dfs` operations and
  host Python/PyArrow. Disk free was 19.47 GiB before and 18.35 GiB at the final
  snapshot (above the 8 GiB guard). NameNode + 3 DataNodes stayed running and
  all seven named volumes were preserved; no prune, `down -v`, or volume
  deletion was used.
- **Code completed.** Added `src/products/hdfs_store.py` (atomic HDFS
  directory staging/rename, download, listing/fsck capture, bounded file reads),
  `src/products/verify.py` (independent per-product PyArrow/contract/business
  verification), and rewrote `src/products/publish.py` to build the typed
  metadata-only KITTI manifest, publish the verified streaming staging bytes,
  enforce idempotency/no-overwrite/archive-before-replace, perform fresh HDFS
  read-back of all four products, and generate catalogue/metadata/evidence/docs.
  `src/products/validate.py` now enforces RFC 3339 `format: date-time`.
  `scripts/70_publish_products.ps1` invokes the publisher with captured output,
  copies the log, and exits non-zero on failure. `src/quality/acceptance.py`
  now requires actual AC07 read-back evidence and an HDFS listing containing all
  four product paths, not merely a local catalogue.
- **Initial publication and transient bug.** Run
  `publish-20261216T034031Z-14c72d0d` atomically published
  `road_image_manifest_v1` (dataset SHA-256 `793cd6fa...`) and
  `traffic_window_metrics_v1` (dataset SHA-256 `c5e88556...`), then stopped
  before verification because the KITTI manifest was passed as a parsed dict
  instead of a path (`AttributeError: 'dict' object has no attribute
  'read_text'`). The publisher bug was fixed; published product bytes were not
  touched.
- **Successful and idempotent runs.** Run
  `publish-20261216T034806Z-f04fce9b` verified all four products and uploaded
  the catalogue. Final run `publish-20261216T035224Z-6c6802dc` again found both
  new product directories byte-identical and recorded
  `unchanged_existing_identical` (no overwrite; no `_archive/` entry). Every run
  independently downloaded `/gold/products` fresh and read it with PyArrow.
- **Published products (actual HDFS read-back).**
  `traffic_hourly_v1` 40,565 rows, parquet SHA-256 `e58a06f4...622d`, dataset
  `58b7cabc...1748`, 15/15 business checks;
  `traffic_features_v1` 40,565 rows (32,128 train / 8,437 test), dataset
  `45bbdf3d...6e61`, 19/19 checks;
  `road_image_manifest_v1` 7,481 rows, 51,865 objects, parquet
  `ed4631ec...2e61`, 23/23 checks, metadata-only with
  `image_available=false` and null image size/sha256;
  `traffic_window_metrics_v1` 13,000 rows, sum `event_count` 13,000, sum
  `traffic_count_total` 42,529,890, parquet `b94a30c8...4594bb` equal to the
  preserved T04 staging file, 24/24 checks, at-least-once guarantee, open-tail
  event absent.
  Full-row contract validation: 0 failed rows for all four products. Evidence:
  `evidence/AC07/product_readback_verification.json` (`all_passed=true`,
  `passed_count=4`), `contract_validation.json`, `checksums.json`,
  `baseline_preservation.json`, `lineage.json`, `kitti_limitations.json`,
  `metadata/`, `reports/`, `schemas/`, `readback_copies/`,
  `publication_log.jsonl`, HDFS listing/fsck, environment snapshots, and the
  generated `docs/DATA_PRODUCT_CATALOGUE.md` / `docs/DATA_PRODUCTS.md`.
- **Preservation.** Fresh end-of-run HDFS snapshots matched the pre-publication
  baseline for `traffic_hourly_v1` (`58b7cabc...`), `traffic_features_v1`
  (`45bbdf3d...`), `tlc_daily_zone_v1` (32 files), and the streaming staging
  file (`b94a30c8...` before and after). `hdfs fsck /gold/products`: HEALTHY,
  3 DataNodes, 48 files, 43 blocks, average replication 3.0, 0 missing/corrupt.
  Catalogue/metadata JSON was stored under `/gold/products/_catalog/`; product
  data directories remain clean.
- **Tests and acceptance.** Added `tests/unit/test_product_publication.py` and
  `tests/integration/test_published_products.py` (reads the actual HDFS
  read-back Parquet copies). `scripts/80_run_tests.ps1` exit 0: unit **68
  passed** (4.05 s), integration **31 passed, 0 skipped** (6.57 s);
  `compileall` exit 0. `python -m src.quality.acceptance` now reports **7
  verified (AC01-AC07), 2 partial (AC08, AC09), 0 pending**; AC07 note:
  "4/4 official products catalogued, contract-validated, and independently read
  back from HDFS (4/4 passed); batch outputs and staging source preserved."
- **Honest notes.** KITTI pixels were not downloaded and are not redistributed;
  the metadata-only manifest is permitted by the official specification and
  contract, so AC07 is not blocked. Streaming was not rerun; the window product
  is a byte-identical publication of verified T04 staging. No commit or push was
  made. AC08's separate idempotent rerun and the T09 dashboard remain pending
  and were not executed in this phase.

## 2026-12-16 — Professionalization, cleanup audit, and documentation

- **Identity.** Standardized official identity to **Smart City Traffic Data
  Platform** (`SCTP`), subtitle *"A Distributed Big Data Platform for Traffic
  Analytics and Real-Time Stream Processing."*, Student ID `231091015`,
  repository `course-bigdata-analytics`, submission directory
  `04-projects/231091015/`. Updated `configs/pipeline.yaml` (`display_name`,
  `brand`, `subtitle`, verified `student_id`; retained lowercase machine slug
  `smart-city-traffic-data-platform` and `short_name: sctp` for compatibility
  with the published product catalogue).
- **New documentation.** Created `docs/PROJECT_IDENTITY.md`,
  `docs/CLEANUP_AUDIT.md`, `docs/FILE_NAMING_STANDARD.md`, and
  `docs/PROJECT_STRUCTURE.md`. Rewrote `README.md` with the required identity
  header and all 21 required sections using only recorded facts. Updated
  `docs/PROGRESS.md`, `docs/TASK_TRACEABILITY.md`, `docs/EVIDENCE_INDEX.md`,
  `docs/DASHBOARD_GUIDE.md`, and `docs/SUBMISSION_CHECKLIST.md`.
- **Dashboard identity (documented only).** Recorded page title `Smart City
  Traffic Data Platform`, brand `SCTP`, and subtitle `Distributed Traffic
  Analytics and Streaming Platform` in `docs/DASHBOARD_GUIDE.md` and
  `docs/PROJECT_IDENTITY.md`. T09 was not implemented, started, or captured;
  AC09 remains partial and `evidence/AC09/dashboard.png` is still absent.
- **Cleanup.** Removed only proven-unnecessary items: duplicate unreferenced
  `outputs/logs/verify_hdfs_outputs.py` (SHA-256 identical to preserved
  `evidence/AC03/hdfs_readback_verification.py`), empty unused package
  `src/analytics/` (`__init__.py` only), and empty directories `notebooks/`,
  `data/local/`, `evidence/AC03/samples_run3/`. No official product, evidence
  mirror, contract, script, Docker volume, or HDFS data was touched. All
  remaining duplicate groups are intentional evidence/output mirrors or
  script-generated samples and were preserved.
- **Broken reference fixed.** `evidence/AC09/visualisation_sources.md` now
  references the existing `evidence/AC08/recovery/09_duplicate_resend.txt`
  instead of the nonexistent `08_duplicate_after_restart.txt`.
- **Verification.** Final `compileall`, Python imports, script-path check,
  Compose config, unit tests, integration tests, product contract/read-back
  checks, acceptance matrix, and lightweight HDFS product listing/fsck were
  executed and recorded in `docs/CLEANUP_AUDIT.md`. Acceptance remains
  **7 verified (AC01–AC07), 2 partial (AC08, AC09), 0 pending**. No T08 rerun
  or T09 dashboard execution was started, and no commit/push was made.

## 2026-12-17 — T08/AC08 idempotent rerun and deployment verification

- **Baseline.** Captured complete pre-rerun baseline under
  `evidence/AC08/rerun/before/` (Git/Docker state, NameNode/3 DataNodes,
  replication 3, product listings/hashes/counts/metadata/read-back/contracts,
  source and manifest integrity, acceptance matrix, resource preflight).
  Baseline host available RAM was 0.88 GiB (< 1.5 GiB guard) and free disk
  18.29 GiB (> 8 GiB guard).
- **Idempotent reruns.** Executed `scripts/58_rerun_idempotency.ps1` twice
  (`run01`, `run02`); both exited 0. Sources were reused (UCI ZIP, TLC Parquet,
  KITTI labels, Open-Meteo archive), source bytes stayed unchanged before/after
  and across runs, and the optional KITTI devkit was not retried after the
  prior manifest recorded it unavailable. Manifest bytes changed only in
  retrieval/profiling timestamps; stable fields and recorded source hashes were
  unchanged.
- **Product integrity.** Both reruns preserved all four products
  byte-identically (files, dataset SHA-256, counts, schemas, metadata, Parquet
  read-back, contracts, business checks), with HDFS `/gold/products` HEALTHY
  (48 files, replication 3.0, 3 DataNodes, 0 missing/corrupt), staging SHA-256
  and catalogue unchanged.
- **Publication idempotency.** Read-only `publication-check` passed: identical
  incoming bytes yield `unchanged_existing_identical`; differing bytes raise
  `PublicationConflictError` unless explicitly replaced. `hdfs_writes_performed`
  and `replace_existing_used` were both false.
- **Deployment verification.** Compose config with all profiles validated
  (exit 0); six runtime images present. Ran two full shutdown/storage-startup
  cycles via `scripts/99_stop_all.ps1` and `scripts/20_start_storage.ps1
  -SkipDatasetUpload -SkipSparkSmoke` with isolated evidence directories. Both
  cycles stopped all containers, preserved all seven named volumes, restored
  HDFS with 3/3 DataNodes and byte-identical smoke read-back, and preserved all
  four products against the baseline. Heavy Spark/Flink startup was **BLOCKED**
  by the host RAM guard; dashboard/T09 and full image rebuild were **NOT
  EXECUTED**.
- **Code/documentation.** `src/quality/acceptance.py::check_recovery` now
  requires the two-run rerun summary and key idempotency fields;
  `scripts/20_start_storage.ps1` gained `-EvidenceDir`; `src/ingestion/kitti.py`
  avoids retrying an absent optional devkit on rerun;
  `src/quality/rerun_verification.py` finalize consumes deployment verification
  and acceptance summary counts. Added `docs/REPRODUCIBILITY_REPORT.md` and
  `docs/DEPLOYMENT_GUIDE.md` and updated status/evidence docs to **8 verified
  (AC01–AC08), 1 partial (AC09), 0 pending**. No commit or push was made.
- **Final verification.** `scripts/80_run_tests.ps1` passed 68 unit tests and
  31 integration tests (exit 0); `python -m src.quality.acceptance` refreshed
  both matrices (AC08 verified, AC09 partial; exit 1 is expected while AC09 is
  partial); `rerun_verification finalize` exited 0. Final live check confirmed
  NameNode healthy, three DataNodes up, all seven named volumes present, HDFS
  `/gold/products` HEALTHY, and free disk 17.06 GiB.

## 2026-12-17 — T09/AC09 dashboard implementation, local launch, tests, and capture

- **Modular dashboard.** Implemented `src/visualisation/dashboard.py` with five
  pages (Overview; Traffic Analytics; Streaming Analytics; Data Products;
  Quality & Performance), `src/visualisation/app.py` as a `runpy` compatibility
  wrapper, `src/visualisation/components/{layout,charts}.py`, and
  `src/visualisation/data/{repository,transforms,source_trace,preflight_cli}.py`.
  Shared identity constants render page title `Smart City Traffic Data
  Platform`, brand `SCTP`, subtitle `Distributed Traffic Analytics and Streaming
  Platform`, Student ID `231091015`. Added `.streamlit/config.toml`; no new
  Python packages were installed (existing `.venv`: Streamlit 1.41.1, Plotly
  5.24.1, pandas 2.2.3, PyArrow 18.1.0, Pillow 11.3.0, tornado, pytest 8.3.4).
- **Verified artifact loading.** Product-backed tables/charts load local
  read-back copies under `evidence/AC07/readback_copies/<product>/` and verify
  per-file SHA-256 against `outputs/products/product_catalog.json`, catalog row
  count, schema columns against `contracts/<product>.schema.json`, and every
  row via `validate_rows`. Missing files/columns/hash/schema/row/contract
  problems raise `DashboardDataError` and render explicit error panels. No
  hard-coded business metrics or synthetic series.
- **Traceability and disclosures.** `src/visualisation/data/source_trace.py`
  defines 22 field-level visualisation entries (page, product/report, file/HDFS
  path, fields, transformations, units, filters, limitations) and generates
  `docs/VISUALISATION_SOURCE_TRACE.md`; every page renders a matching **Data
  source & traceability** expander and figure source captions. Streaming is
  labelled **Historical Kafka/Flink Event Replay** with **at-least-once**
  (`at_least_once_kafka_sink`) and recorded last-verified run/recovery info
  (never LIVE/RUNNING or exactly-once). Data Products shows exactly the four
  official products and discloses KITTI metadata-only (7,481 labels,
  `image_available=false`, 0 images, sizes/SHA-256 unavailable, no fictional
  previews); `tlc_daily_zone_v1` is separated as additional analytics. Traffic
  filters use actual fields; feature split respects 32,128 train / 8,437 test
  with no model training. Quality & Performance includes UCI/TLC/weather
  reconciliation, rules, provenance/lineage, Spark SQL Q1–Q5 (TLC kept
  semantically separate) and exact benchmark values (CSV 0.479 s vs Parquet
  0.205 s, ≈2.34× faster, ≈3.97× smaller; partitioned 0.203 s vs unpartitioned
  0.206 s with little measured speed improvement).
- **Launchers and real capture tooling.** Added `scripts/90_run_dashboard.ps1`
  (data preflight, binds `127.0.0.1`, `-Port`, `-PreflightOnly`),
  `scripts/95_start_dashboard.ps1` compatibility alias, and
  `scripts/92_capture_dashboard.py` (headless Chrome/Edge DevTools screenshot
  waiting for rendered page text). Fixed launcher to invoke Streamlit with
  `python.exe -m streamlit`.
- **Tests.** Added `tests/unit/test_dashboard_data.py` (17 tests),
  `tests/integration/test_dashboard_artifacts.py`, and
  `tests/integration/test_dashboard_ui.py` (21 dashboard integration/UI tests
  including AppTest rendering of all five pages, identity, filters, replay
  label, KITTI disclosure, SQL/benchmark values, launcher preflight). Final
  `scripts/80_run_tests.ps1`: **85 unit + 52 integration passed, 0 skipped**;
  `python -m compileall -q src tests scripts` exit 0.
- **Live run and resources.** Launched via
  `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\90_run_dashboard.ps1`;
  preflight passed, Streamlit bound to `127.0.0.1:8501`, health endpoint
  returned HTTP 200 `ok`, root HTTP 200. Measured Streamlit process ~22–30 MiB
  working set / ~430 MiB private memory; host free RAM ~0.7–1.0 GiB; free disk
  ~16–17 GiB (>8 GiB guard). Dashboard started no cluster service.
- **Evidence.** Captured five real PNGs from the running app:
  `evidence/AC09/dashboard.png` (Overview, 1600×1250) and
  `page_traffic_analytics.png`, `page_streaming_analytics.png`,
  `page_data_products.png`, `page_quality_performance.png`; wrote
  `evidence/AC09/dashboard_test_report.json` (14/14 checks true),
  `evidence/AC09/dashboard_startup.log`, updated `evidence/AC09/README.md` and
  `evidence/AC09/visualisation_sources.md`.
- **Acceptance and docs.** Strengthened `src/quality/acceptance.py::check_visualisation`
  to require the real screenshot, five readable page captures, passing
  dashboard test report, startup log with preflight/local URL, source trace
  document and updated mapping. `python -m src.quality.acceptance` refreshed
  both matrices to **9 verified (AC01–AC09), 0 partial, 0 pending** (exit 0).
  Updated `README.md`, `docs/PROGRESS.md`, `docs/TASK_TRACEABILITY.md`,
  `docs/EVIDENCE_INDEX.md`, `docs/SUBMISSION_CHECKLIST.md`,
  `docs/DASHBOARD_GUIDE.md`, `docs/PROJECT_IDENTITY.md`. No commit or push was
  made; AC01–AC08 products, evidence mirrors, and Docker volumes remain
  untouched.

## Pending entries

No task or acceptance-criterion execution remains pending. Heavy Spark/Flink
reruns remain **BLOCKED** by the 1.5 GiB host RAM guard and are documented as
prior verified execution, not a new run. Human submission actions (Gitee fork,
commit, push after approval, demo rehearsal) are listed in
`docs/SUBMISSION_CHECKLIST.md`.
