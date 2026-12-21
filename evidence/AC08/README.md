# AC08 — Recoverable key pipeline

## What to open

AC08 has two complementary evidence sets:

1. `recovery/` — the controlled savepoint/outage/resume test from T04.
2. `rerun/` — two idempotent ingestion reruns plus deployment restart
   verification executed for T08 on 2026-12-16/17.

### Recovery evidence

`recovery/` contains the ordered steps of the controlled failure test run on
2026-12-16 as part of T04. The same artifacts are mirrored from
`evidence/AC04/recovery/`.

| File | Content |
|---|---|
| `01_job_before_savepoint.txt` | Running job `c892b1dd9b95a1b22c1eebc4b0ba14ed` before savepoint |
| `02_savepoint.txt` | `Savepoint completed. Path: file:/opt/flink/savepoints/savepoint-c892b1-9092837b660a` |
| `03_cancel.txt`, `03b_job_list_after_cancel.txt` | Initial job cancelled; no running job before resume |
| `04_kafka_outage.txt`, `outage_producer.log` | Kafka stopped; producer exit code 1 with `NoBrokersAvailable`, no records produced |
| `backfill_while_down.txt`, `backfill_summary.json`, `backfill_producer.log` | 1,000 genuine Silver events (offsets 12000–12999) produced while Flink was down |
| `pre_resume_offsets.json` | While Flink down: metrics end offset 12000, duplicate end offset 1 |
| `checkpoint_status.json`, `checkpoint_files_before_savepoint.txt`, `checkpoint_volume.json` | 28 completed checkpoints before savepoint; persistent volume `sctp-student_flink_checkpoints` |
| `06_resume_from_savepoint.txt`, `07_job_after_resume.txt`, `recovery_context.json` | New job `049035e1da3623744202a5f80b108105` restored from the savepoint |
| `09_duplicate_resend.txt`, `duplicate_resend_summary.json`, `duplicate_resend.log`, `duplicate_topic_readback.txt` | Genuine Silver offset 0 re-sent; duplicate-topic end offset grew 1 → 2 |
| `recovery_verification.json`, `recovery_verification.txt` | `passed=true`; +1,000 metrics messages / +1,000 distinct rows after resume; duplicate routing confirmed |

Final post-recovery job state is additionally captured under `evidence/AC04/`:
`post_recovery_job_status.json`, `post_recovery_checkpoints.json` (restored=1,
completed=57, failed=1), and `flink_job_list_after_recovery.txt`.

### Idempotent rerun evidence

`rerun/` was produced by `scripts/58_rerun_idempotency.ps1` and
`src/quality/rerun_verification.py`. The default workflow is resource-light and
does not overwrite official products.

| Path | Content |
|---|---|
| `before/` | Complete baseline captured 2026-12-16T12:37:42Z: Git/Docker, volumes, NameNode, 3 DataNodes, replication, product listings/checksums/counts/metadata/read-back/contracts, source/manifest integrity, acceptance matrix, resource preflight |
| `runs/run01/` | First rerun: ingestion log, before/after source and manifest hashes, after snapshot, comparison, publication check |
| `runs/run02/` | Second rerun: same evidence set; proves repeatability |
| `after/` | Latest read-only product snapshot |
| `before_vs_final_comparison.json` | `all_passed=true`; sources unchanged; four products preserved; HDFS healthy |
| `publication_idempotency_check.json` | Read-only decisions; `unchanged_existing_identical`; conflict raised without replace; `hdfs_writes_performed=false`, `replace_existing_used=false` |
| `idempotency_summary.json` | Aggregated summary: `run_count=2`, all runs passed, products preserved, deployment counts, acceptance matrix |
| `deployment/` | Compose config check, images, two shutdown/startup cycles, product comparisons, `deployment_verification.json` |

Key results:

- Both reruns exited 0 and reused every source without re-downloading; source
  bytes were unchanged.
- Manifest bytes changed only in retrieval/profiling timestamps; stable fields
  and recorded source hashes were unchanged.
- All four products remained byte-identical to the baseline:
  `traffic_hourly_v1` 40,565 rows (15/15 checks),
  `traffic_features_v1` 40,565 (19/19),
  `road_image_manifest_v1` 7,481 (23/23),
  `traffic_window_metrics_v1` 13,000 (24/24).
- HDFS `/gold/products` remained HEALTHY with 48 files, average replication
  3.0, three live DataNodes, and 0 missing/corrupt blocks.
- Two documented storage restart cycles preserved all seven named volumes and
  all four products.
- Spark batch and Kafka/Flink profile startups were **BLOCKED** by the host RAM
  guard (0.88 GiB available, below 1.5 GiB); they are not claimed as rerun.
  Dashboard/T09 is **NOT EXECUTED** in AC08.

## Why this is a real recovery test

- The savepoint is on a named volume, not container-local temporary storage.
- Kafka is actually stopped, and the producer failure is captured with exit 1.
- New events accumulate in Kafka while the job is down.
- The job resumes from savepoint state (`restored=1` in Flink checkpoint status),
  not from an empty restart or from a container restart alone.
- A previously processed id is replayed and routed to the duplicate topic,
  proving dedupe keyed state survived.
- Output read-back after resume shows 1,000 new metrics rows, including 999 in
  the backfill event-time range and 1 closing the pre-recovery open tail.

## Boundary

Recovery restores Flink state and Kafka offsets. The Kafka sink remains
at-least-once, so duplicate window emissions are possible; they are collapsed
and counted during materialization. The observed final run had 0 duplicate
metric emissions collapsed, but no exactly-once claim is made. One accepted
backfill event at `2014-06-08T04:00:00Z` remains in checkpointed open-window
state and is explicitly accounted as the open tail.

## AC08 status

**COMPLETED / verified.** `acceptance.py` requires both the recovery artifacts
and a rerun summary with at least two passing runs, preserved products, a
passing publication check, and a passing baseline-vs-final comparison. The
machine-readable matrix reports **8 verified (AC01–AC08), 1 partial (AC09), 0
pending**. Full reports are in `docs/REPRODUCIBILITY_REPORT.md` and
`docs/DEPLOYMENT_GUIDE.md`. No commit or push was made.
