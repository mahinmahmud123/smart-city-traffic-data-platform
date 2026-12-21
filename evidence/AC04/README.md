# AC04 — Correct event-time windows and recovery

This folder contains the verified 2026-12-16 execution of Phase 5 (T04 / AC04).
All traffic values come from HDFS Silver `/silver/uci_traffic_clean`; the only
non-Silver inputs are eight explicitly labelled injected test cases.

## Start with these files

| File | Shows |
|---|---|
| `streaming_summary.json` | Machine-readable final summary: `status=verified`, `failed_checks=[]`, balanced outcome accounting, topic offsets, Flink/checkpoint config, recovery verification, Parquet contract checks, HDFS staging SHA-256 read-back |
| `streaming_evidence.json` | Final Kafka read-back: 13,000 metrics rows, 5 invalid, 1 late, 2 duplicate, beginning offsets 0, retained counts, HDFS staging match |
| `replay_summary.json` | Initial replay: 12,000 genuine events + 8 labelled injections = 12,008 acked, 0 failed, 0 retries, rate 1,000/s |
| `traffic_window_metrics_v1.parquet` | Final 13,000-row five-minute window artifact (same file is in `outputs/streaming/`) |
| `traffic_window_metrics_v1_sample.csv` | Human-readable sample rows |
| `traffic_events_offsets.txt` | Post-replay offset snapshot (superseded by final offsets in `streaming_summary.json`; final end offsets are 13,000 metrics, 5 invalid, 1 late, 2 duplicate) |
| `kafka_topics.txt`, `kafka_topic_configs.txt` | Five topics, 3 partitions, RF 1, `retention.ms=-1` on all five |
| `flink_job_list.txt`, `flink_submit.txt` | Initial job `c892b1dd9b95a1b22c1eebc4b0ba14ed` (later saved/cancelled) |
| `flink_job_list_after_recovery.txt` | Final running job `049035e1da3623744202a5f80b108105` |
| `post_recovery_job_status.json`, `post_recovery_checkpoints.json` | Final job RUNNING state (parallelism 1) and restored checkpoint counts |
| `pre_recovery_streaming_evidence.json` | Pre-recovery state: 12,000 metrics, 5 invalid, 1 late, 1 duplicate, open tail 1 |

## Event-time proof

- Genuine events preserve the Silver `event_time_utc` timestamp (for example
  `2012-10-02T15:00:00Z` .. `2014-04-22T04:00:00Z` for the initial 12,000).
- Flink assigns event time from `event_time`, uses a 60 s bounded
  out-of-orderness watermark (5 s source idleness), 5-minute tumbling windows
  keyed by `road_id`, and 120 s allowed lateness.
- Each output row records `window_start_utc`, `window_end_utc`, `watermark_ms`,
  `event_count`, and `traffic_count_total`. All rows are exactly five-minute
  windows in the materialized contract check.
- The out-of-order injection (within watermark) contributes to a window; the
  expired-late injection is routed to `traffic.events.late`.

## Error cases and labelled injections

| Labelled case | Route | Raw evidence |
|---|---|---|
| `malformed_json` | `traffic.events.invalid` | `invalid_events.jsonl` |
| `missing_required_field_traffic_count` | `traffic.events.invalid` | `invalid_events.jsonl` |
| `invalid_timestamp` | `traffic.events.invalid` | `invalid_events.jsonl` |
| `invalid_numeric_negative` | `traffic.events.invalid` | `invalid_events.jsonl` |
| `invalid_numeric_type` | `traffic.events.invalid` | `invalid_events.jsonl` |
| `expired_late_event` | `traffic.events.late` | `late_events.jsonl` |
| `duplicate_event_id` | `traffic.events.duplicate` | `duplicate_events.jsonl` |
| `out_of_order_within_watermark` | contributing window row | `streaming_summary.json` |

Final outcome balance: **13,009 produced/acked = 5 invalid + 2 duplicate + 1
late + 13,000 contributing + 1 accepted open-tail buffered event**. The final
open-tail event (`2014-06-08T04:00:00Z`) remains in checkpointed Flink state
because the finite replay has no later event to advance the watermark; it is
reported explicitly and never silently discarded.

## Delivery boundary and staging

`delivery_guarantee=at_least_once_kafka_sink`; no exactly-once claim is made.
Observed duplicate at-least-once emissions collapsed during read-back: 0. The
materializer uses manual partition assignment for deterministic read-back and
checks that output-topic beginning offsets are 0 (no Kafka retention deletion).

Durable staging is only:
`/gold/staging/streaming/traffic_window_metrics_v1/traffic_window_metrics_v1.parquet`
(208,211 bytes, SHA-256
`b94a30c8b280b5e2031f88a37b44d4a761d89470e6c85fe7f2aa5810994594bb`, upload and
read-back matched). The verified batch products under `/gold/products/` were
not overwritten, and `traffic_window_metrics_v1` was **not** published as a
T07 product.

## Recovery

`recovery/` contains the ordered savepoint, cancellation, Kafka outage,
backfill-while-down, resume, duplicate-resend, and verification artifacts.
The same recovery artifacts are mirrored at `evidence/AC08/recovery/`.

- Savepoint: `file:/opt/flink/savepoints/savepoint-c892b1-9092837b660a`
- Pre-resume metrics end offset: 12,000; final: 13,000 (+1,000 after resume)
- New distinct rows after resume: 1,000 (999 in backfill range plus 1 closing
  the pre-recovery open tail)
- Duplicate topic grew from 1 to 2 after resending Silver offset 0, proving
  dedupe state survived restore
- `recovery_verification.json`: `passed=true`

See `docs/STREAMING_PROCESSING_REPORT.md` and
`docs/STREAMING_RECOVERY_REPORT.md` for the full measured narrative.

## Resource and cleanup snapshots

`resource_samples.csv` records memory/disk samples through the run;
`final_environment_before_stop.txt` and `post_stop_environment.txt` record the
final container/volume/HDFS state. After verification, only Kafka and Flink
containers were stopped. HDFS NameNode, three DataNodes, all seven named
volumes, and the staging artifact remain intact.
