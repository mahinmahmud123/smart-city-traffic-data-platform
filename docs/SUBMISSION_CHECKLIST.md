# Submission Checklist

## Blocking human steps

- [x] **Student identity and project identity.** Official project identity is
      **Smart City Traffic Data Platform** (`SCTP`) — *A Distributed Big Data
      Platform for Traffic Analytics and Real-Time Stream Processing.* Student
      ID and submission directory are `231091015` and
      `04-projects/231091015/`; manifests, configuration, and current docs are
      aligned to this identity. (Historical log entries mentioning the earlier
      temporary `_student-id-pending` directory describe the pre-rename state.)
      No script hard-codes the directory name.
- [ ] **Fork.** Create the personal Gitee fork of
      `https://gitee.com/gitconomy/course-bigdata-analytics`, copy this project
      directory `04-projects/231091015/` into the fork at the same path, and
      commit. Do not commit from this assistant session.
- [ ] **Push.** Push only after reviewing `git status` for secrets and large
      files. `data/raw/`, the venv, and generated Parquet are ignored.
- [x] **KITTI metadata-only decision.** The official final-project
      specification §7 and the `road_image_manifest_v1` contract permit a
      metadata-only manifest with `image_available=false`, null
      `file_size_bytes`, and null `sha256`. The product is published truthfully
      as metadata-only, not blocked (`evidence/AC07/kitti_limitations.json`).
      Supplying licensed KITTI images locally remains optional enrichment.
- [x] **Dashboard execution and capture.** Dashboard implemented in
      `src/visualisation/dashboard.py`, launched via `scripts/90_run_dashboard.ps1`
      on `127.0.0.1:8501`, verified by HTTP health check, AppTest, 38 dashboard
      tests and full test suite, and captured in five real screenshots under
      `evidence/AC09/` (2026-12-17). AC09 verified.
- [ ] **Demo rehearsal.** Walk through the live dashboard (Overview, Traffic
      Analytics, Streaming Analytics labelled Historical Kafka/Flink Event
      Replay, Data Products with KITTI metadata-only disclosure, Quality &
      Performance with Spark SQL Q1–Q5 and benchmark), one batch figure, one
      streaming figure, one benchmark chart, and the recovery evidence.

## Repository hygiene

- [ ] No `.env`, credentials, tokens, or private keys.
- [ ] No `data/raw/` payloads committed (licensing/size).
- [ ] No Docker volumes or unrelated images removed.
- [ ] `outputs/` contains only small reports/samples needed as evidence.
- [ ] `_course_reference` is not part of the submission.

## Verification commands

```powershell
.\scripts\80_run_tests.ps1
.\scripts\90_collect_evidence.ps1
Get-Content docs\acceptance_matrix.json
```

Current state after T09/AC09: **9/9 `verified` (AC01–AC09), 0 partial, 0
pending** (`python -m src.quality.acceptance` exit 0). Heavy Spark/Flink reruns
remain **BLOCKED** by the host RAM guard and are labelled as prior verified
execution, not new execution.

## Evidence to open during the demo

1. `evidence/AC02/hdfs_dfsadmin_report.txt` — 3 live DataNodes.
2. `evidence/AC03/spark_batch_summary.json` — reconciliation and 1M+ TLC.
3. `evidence/AC04/streaming_evidence.json` — 10k+ events, invalid/late/duplicate.
4. `evidence/AC06/benchmark_report.json` — 4 strategies × 3 runs.
5. `evidence/AC08/recovery/02_savepoint.txt` + `07_job_after_resume.txt`;
   `evidence/AC08/rerun/idempotency_summary.json` and
   `evidence/AC08/rerun/deployment/deployment_verification.json` for rerun and
   restart evidence.
6. `evidence/AC07/product_readback_verification.json` — 4/4 products passed
   independent HDFS read-back; `evidence/AC07/product_catalog.json` — catalogue
   and 0 failed contract rows.
7. `evidence/AC09/dashboard.png` (real Overview capture) and
   `evidence/AC09/page_*.png` (all four remaining pages);
   `evidence/AC09/dashboard_test_report.json` and `dashboard_startup.log`;
   `docs/VISUALISATION_SOURCE_TRACE.md`.

## Final wording to keep

- "Historical replay", not live traffic.
- "At-least-once Kafka sink", not exactly-once.
- "Metadata-only KITTI manifest", not an image dataset.
- "One I-94 westbound segment", not city-wide traffic.
- "Taxi trips are a separate mobility semantic", not a traffic join.
