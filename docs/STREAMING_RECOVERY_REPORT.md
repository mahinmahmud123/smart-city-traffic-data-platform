# Streaming Recovery Report (T04 / AC04, supporting AC08)

This report records the controlled failure-recovery test executed by
`scripts/56_recovery_test.ps1` on 2026-12-16 UTC. Recovery was proven from a
real Flink savepoint and Kafka offset/state restore, **not** by claiming that a
container restart alone recovers the pipeline. Raw evidence is in
`evidence/AC04/recovery/` and is mirrored to `evidence/AC08/recovery/`.

## 1. Pre-recovery baseline

| Item | Measured value |
|---|---|
| Initial job | `c892b1dd9b95a1b22c1eebc4b0ba14ed`, RUNNING |
| Initial replay | 12,000 genuine + 8 injected = 12,008 acked, 0 failed, 0 retries |
| Pre-recovery metrics | 12,000 rows, 12,000 messages, ends at offset 12,000 across 3 partitions (`[4074, 4051, 3875]`) |
| Pre-recovery invalid | 5 |
| Pre-recovery late | 1 (`injected-late-event-000001`) |
| Pre-recovery duplicate | 1 (`uci-silver-e5e80bea9f9703bb093f`) |
| Pre-recovery open tail | 1 accepted genuine event at `2014-04-22T04:00:00Z` retained in window state |
| Completed checkpoints before savepoint | **28** completed, 2 failed, 0 in progress (30 total in captured status) |
| Latest completed checkpoint | `chk-28`, state size 528,422 bytes, end-to-end duration 113 ms |
| Checkpoint volume | `sctp-student_flink_checkpoints` mounted at `/opt/flink/checkpoints` |
| Savepoint volume | `sctp-student_flink_savepoints` mounted at `/opt/flink/savepoints` |
| Persistence proof | `checkpoint_files_before_savepoint.txt` lists `chk-26`, `chk-27`, `chk-28` metadata/state under the named volume path |

The pre-recovery job had already tolerated two failed checkpoints during the
heavy historical replay; the job stayed RUNNING and 28 checkpoints completed,
so savepoint creation operated on checkpointed state rather than an empty
restart.

## 2. Controlled outage and recovery steps

1. **Savepoint.** `flink stop --savepointPath` (via script 56) completed with:
   `file:/opt/flink/savepoints/savepoint-c892b1-9092837b660a`
   (`02_savepoint.txt`).
2. **Cancel.** The initial job was cancelled (`03_cancel.txt`) and the running
   job list became empty (`03b_job_list_after_cancel.txt`). The savepoint
   remained on the persistent volume.
3. **Kafka outage.** Kafka was stopped. A probe producer attempt exited with
   **code 1** and logged
   `Kafka broker unavailable at localhost:29092; no records were produced:
   NoBrokersAvailable: NoBrokersAvailable` (`04_kafka_outage.txt`,
   `outage_producer.log`). No false success was reported.
4. **Kafka restart and backlog while Flink down.** Kafka was restarted. The
   backfill producer replayed 1,000 genuine Silver events from offsets
   `[12000, 13000)` with replay id `02c24d6b9c680d841b50b8f6`; 1,000 were
   acknowledged, 0 failed, 0 retries, elapsed 1.609 s, event-time range
   `2014-04-22T05:00:00Z` .. `2014-06-08T04:00:00Z`
   (`backfill_summary.json`, `backfill_while_down.txt`).
5. **Pre-resume snapshot while Flink down.** `pre_resume_offsets.json` recorded
   metrics end offset **12,000** and duplicate end offset **1**. No new metrics
   had been emitted while Flink was down.
6. **Resume from savepoint.** The job was submitted with the savepoint path and
   became RUNNING as new job id
   `049035e1da3623744202a5f80b108105` at 02:51:15 UTC
   (`06_resume_from_savepoint.txt`, `07_job_after_resume.txt`).
7. **Post-recovery state check.** The resumed job's checkpoint status recorded
   `restored=1`, `completed=57`, `failed=1`, `in_progress=0` (`total=58`), and
   3 running tasks at parallelism 1 (`post_recovery_checkpoints.json`,
   `post_recovery_job_status.json`, `evidence/AC04/`). This is direct evidence
   that Flink restored operator state from the savepoint.
8. **Continued processing.** Post-resume probes and verification observed:
   - metrics end offset grew from **12,000 to 13,000**;
   - **1,000** new metrics messages and **1,000** distinct window rows appeared;
   - 1 row closed the previously open initial tail window at
     `2014-04-22T04:00:00Z`; **999** new rows fall in the backfill window range
     beginning `2014-04-22T05:00:00Z` (sample rows shown from 05:00 through
     09:00 in `recovery_verification.json`); the remaining backfill event is
     the new final open tail at `2014-06-08T04:00:00Z`;
   - all output-topic beginning offsets remained 0, proving no retention
     deletion.
9. **Duplicate routing from restored state.** Silver offset 0 was re-sent as a
   genuine event (`replay_id=cef0329dfa817649907fff4d`, event id
   `uci-silver-9ee20f860de19278da84`, acked 1, 0 failed). Duplicate-topic end
   offset grew from **1 to 2**, and `duplicate_topic_readback.txt` shows both
   the original injected duplicate and the newly resent event. The re-sent
   record was therefore recognised against dedupe state restored from the
   savepoint rather than being treated as new.
10. **Verification result.** `recovery_verification.json` reports
    `passed=true`, `metrics_growth_confirmed=true`,
    `duplicate_routing_confirmed=true`,
    `new_duplicate_messages_after_resume=1`, and
    `resent_event_routed_to_duplicate_topic_count=1`. The final materializer
    and summary builder also passed using this evidence.

## 3. Recovery timeline

| Time (UTC, 2026-12-16) | Event |
|---|---|
| 02:39:45 | Initial PyFlink job `c892b1dd...` submitted |
| 02:40:42 – 02:41:28 | Initial 12,008-record replay produced (24.016 s elapsed including export) |
| ~02:42 | Pre-recovery drain observed: metrics 12,000, invalid 5, late 1, duplicate 1 |
| 02:47:24 | Pre-recovery materialization completed and HDFS staging SHA-256 matched |
| 02:47:39 | Recovery test started |
| 02:48 – 02:49 | Savepoint completed, initial job cancelled, Kafka stopped, outage probe exited code 1 |
| 02:50:10 | Pre-resume offset snapshot while Flink down: metrics 12,000, duplicate 1 |
| 02:50:11 – 02:50:29 | Backfill of 1,000 genuine events acknowledged while Flink down |
| 02:51:15 | Job resumed from savepoint as `049035e1...` |
| 02:52:01 – 02:52:54 | Duplicate resend, duplicate-topic growth to 2, verification passed |
| 02:53:30 | Recovery script finished |
| 02:56:17 – 02:56:19 | Final materialization completed; HDFS staging SHA-256 matched |
| 02:58:52 | Final summary built with `status=verified` and balanced accounting |
| 11:01 local (03:01 UTC) | Kafka and Flink containers stopped; HDFS containers and all volumes preserved |

## 4. Final verified state

| Measure | Value |
|---|---|
| Total produced and acked | 13,009 |
| Invalid | 5 (five distinct labelled cases, one each) |
| Duplicate | 2 (injected duplicate + post-recovery resend) |
| Late | 1 (`injected-late-event-000001`) |
| Contributing to emitted windows | 13,000 |
| Accepted open-tail events | 1 (`2014-06-08T04:00:00Z` window, checkpointed state, explicitly accounted) |
| Reconciliation | `13,009 = 5 + 2 + 1 + 13,000 + 1` (balanced) |
| Window Parquet rows | 13,000; sum `event_count` 13,000; sum `traffic_count_total` 42,529,890 |
| HDFS staging | `/gold/staging/streaming/traffic_window_metrics_v1/traffic_window_metrics_v1.parquet`, 208,211 bytes, SHA-256 `b94a30c8b280b5e2031f88a37b44d4a761d89470e6c85fe7f2aa5810994594bb` |
| Summary status | `verified`, `failed_checks=[]` |

## 5. What this proves and what it does not prove

**Proven:**

- Checkpoints were completed and written to the persistent named volume.
- A savepoint was created, the job was cancelled, and the savepoint was used
  to restore a new job with `restored=1` in Flink checkpoint status.
- Kafka unavailability caused a real producer failure (nonzero exit and
  `NoBrokersAvailable`), with no records reported as produced.
- Backlog produced while Flink was down was processed after resume, evidenced
  by metrics growth and new event-time window rows.
- Deduplication state survived the savepoint restore, evidenced by the
  post-recovery resend of a previously seen event id landing on
  `traffic.events.duplicate`.

**Boundaries:**

- This does **not** establish end-to-end exactly-once processing. Both the
  metrics and side-topic Kafka sinks use `DeliveryGuarantee.AT_LEAST_ONCE`.
  The observed run had 0 duplicate metric emissions collapsed, but the
  contract remains at-least-once.
- Recovery is proven from Flink savepoint state and Kafka offset restore, not
  from a bare container restart.
- There is one Kafka broker and one TaskManager slot; no broker replication or
  high-availability claim is made.
- The single open-tail event is retained state, not an emitted row; it is
  explicitly reported in the accounting rather than discarded.
- The recovery evidence in this report is complete and valid on its own.
  AC08 was subsequently verified by two idempotent ingestion reruns and two HDFS
  restart cycles in `evidence/AC08/rerun/`; heavy Spark/Flink reruns were
  **BLOCKED** by the host RAM guard and are not claimed as new execution.
