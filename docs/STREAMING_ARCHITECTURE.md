# Streaming Architecture (T04 / AC04)

## 1. Scope

Phase 5 replays genuine historical UCI traffic observations from the verified HDFS
Silver layer through **Apache Kafka 4.4.0** into **Apache Flink 1.20.5
(PyFlink)** running as real containers on the existing Docker topology. No
Python simulation is used and no traffic values are fabricated. Injected edge
cases are explicitly labelled test records and are never counted as honest
source events.

The streaming stack is an educational single-host deployment:

| Service | Image | Role | Container limit |
|---|---|---|---|
| `kafka` | `sctp/kafka:4.4.0` | Single KRaft broker/controller, 3 default partitions | 640 MB |
| `flink-jobmanager` | `sctp/flink:1.20.5` | Job coordination, REST/UI on host `18083 -> 8081` | 750 MB |
| `flink-taskmanager` | `sctp/flink:1.20.5` | 1 task slot, runs the PyFlink pipeline | 1000 MB |
| HDFS NameNode + 3 DataNodes | `sctp/hadoop:3.5.0` | Source Silver storage and durable staging target | unchanged |

Host port `8083` is occupied by an unrelated local Java service, so
`compose.lowmem.yaml` publishes the Flink REST/UI on **18083** (`18083:8081`).
The container-internal Flink port stays 8081. Only the `streaming` profile runs
alongside the always-on storage services; the Spark batch profile is stopped.
The existing images are reused without rebuilding. Kafka topic replication factor
is 1 because there is one broker, so no broker-replication or HA claim is made.

## 2. Data source and provenance

The producer reads the accepted, typed UCI rows in HDFS at
`/silver/uci_traffic_clean` (40,565 rows, Snappy Parquet, Hive partition
`direction=westbound`, produced by the verified T03 Spark batch). Because the
host has no Hadoop client, `src/streaming/hdfs_io.py` exports the directory
read-only through the running NameNode container to
`outputs/streaming/silver_uci_export` for PyArrow dataset reading.

Rows are ordered deterministically by `(event_time_utc, road_id)`. The initial
replay uses offsets `[0, 12000)`; recovery backfill uses offsets `[12000, 13000)`.
Each genuine event preserves:

- `event_time` = Silver `event_time_utc` formatted as ISO-8601 UTC with `Z`;
  this is the genuine historical observation time, not the wall-clock replay
  time (UCI local CST was already converted with fixed UTC-06:00 in the batch);
- `source_timestamp` = raw UCI `date_time` string;
- `source_id`, `source_timezone`, `road_id`, `road_name`, `district`,
  `direction`, `traffic_count` (`traffic_volume_value`), `traffic_unit`,
  weather attributes;
- `source_type="historical_silver_parquet"`, `source_hdfs_path`,
  `source_partition`, `source_offset`, `replayed_at_utc`;
- `source_label="historical_source_replay"`,
  `is_injected_test_record=false`.

`event_id` is deterministic:
`uci-silver-` + first 20 hex chars of
`SHA-256(road_id + "|" + event_time_utc)`. Silver has one accepted row per road
and UTC hour, so each derived key is stable and unique. `replay_id` hashes the
ordered genuine event-id list. Producer `acks=all`, bounded retries,
delivery-confirmation futures, error logging, acked/failed/retry counters, and a
configurable rate limit (`--rate`, default 1000 events/s in the operator script)
are recorded in `replay_summary.json`.

## 3. Kafka topics

All five topics are created explicitly with 3 partitions and replication factor
1. **All five also set `retention.ms=-1`** (`scripts/50_start_streaming.ps1`
creates them with that config and idempotently applies
`kafka-configs.sh --alter --add-config retention.ms=-1`;
`replay_producer.ensure_topics` uses `configs={"retention.ms": "-1"}`). This is
required because the Flink Kafka sink stamps metric records with their
historical event-time window timestamps (for example 2013), which Kafka's
default 7-day retention would otherwise delete.

| Topic | Purpose |
|---|---|
| `traffic.events` | Keyed (`road_id`) historical replay events and labelled injections |
| `traffic.window.metrics` | Flink five-minute event-time window metric JSON rows |
| `traffic.events.invalid` | Raw payloads rejected by validation (malformed JSON, missing field, invalid timestamp, invalid numeric value) |
| `traffic.events.late` | Structurally valid first-seen events older than the allowed lateness |
| `traffic.events.duplicate` | Structurally valid events whose `event_id` was already seen (keyed state) |

The producer is configured with `acks=all`, `linger.ms=20`, retries, timeouts,
and delivery confirmation per batch. When Kafka is stopped it logs an error and
exits nonzero without reporting success. After replay,
`scripts/55_replay_streaming.ps1` captures the offset snapshot through the host
Kafka client (`src.streaming.verify_recovery snapshot`) instead of launching an
extra JVM inside the 640 MB Kafka container.

## 4. Flink job semantics

Implemented in `src/streaming/flink_traffic_windows.py`; pure validation and
aggregation rules in `src/streaming/event_rules.py` are shared with unit tests.

```
KafkaSource(traffic.events, earliest, group sctp-flink-windows, offsets on checkpoint)
  -> ValidateTrafficEvent (MapFunction)
       -> invalid side stream -> Kafka sink traffic.events.invalid
       -> valid
  -> key_by(event_id) -> DeduplicateByEventId (KeyedProcessFunction, ValueState<Boolean>)
       -> duplicate stream -> Kafka sink traffic.events.duplicate
       -> first-seen
  -> assign event time from event.event_time (ISO-8601 with UTC offset)
     WatermarkStrategy: bounded out-of-orderness 60 s, source idleness 5 s
  -> key_by(road_id) -> TumblingEventTimeWindows 5 minutes
       allowed lateness 120 s; side output late data
       -> AggregateWindow (ProcessWindowFunction) -> Kafka sink traffic.window.metrics
       -> expired late stream -> Kafka sink traffic.events.late
```

| Requirement | Actual configuration |
|---|---|
| Event-time semantics | Timestamp assigner parses each event's preserved `event_time` ISO-8601 UTC timestamp; watermarks are event-time based, not processing time |
| Watermark | Bounded out-of-orderness **60 s**; source idleness **5 s** |
| Window | **5-minute tumbling event-time window**, keyed by `road_id` |
| Allowed lateness | **120 s**; events arriving after window end + allowed lateness go to the late side output and are not added back into emitted window rows |
| Validation | Required fields `event_id`, `road_id`, `source_label`, `event_time`, `traffic_count`; source label must be `historical_source_replay`; timestamp must parse and include UTC offset; `traffic_count` must be a nonnegative integer (booleans/floats/strings rejected) |
| Deduplication | First valid occurrence of `event_id` is processed; subsequent copies are routed to the duplicate topic; keyed boolean state is included in checkpoints/savepoints |
| Parallelism | **1** (`FLINK_PARALLELISM` default 1, `parallelism.default: 1`) |
| Task slots | **1** TaskManager slot |
| Checkpoint interval | **10 s** (`env.enable_checkpointing(10000)` and `execution.checkpointing.interval: 10s`) |
| Checkpoint timeout / tolerance | **300 s timeout**, minimum pause **5 s**, **3 tolerable failed checkpoints** (`compose.lowmem.yaml`) so a slow barrier during the CPU-heavy historical replay does not restart the job |
| State backend | **HashMapStateBackend** (`state.backend.type: hashmap`) with checkpoint storage `filesystem` (`state.checkpoint-storage: filesystem`), retaining 3 checkpoints |
| Checkpoint/savepoint storage | `file:///opt/flink/checkpoints` and `file:///opt/flink/savepoints` on named persistent volumes `sctp-student_flink_checkpoints` / `sctp-student_flink_savepoints`; `RETAIN_ON_CANCELLATION` |
| Restart strategy | Explicit `fixed-delay`: 3 attempts, 10 s delay (for unexpected task failures); controlled savepoint restore is a separate operator action |
| Sink semantics | **AT_LEAST_ONCE** Kafka sinks (`DeliveryGuarantee.AT_LEAST_ONCE`) for metrics and side topics; **no end-to-end exactly-once claim** |

Observed checkpoint statistics are recorded in `evidence/AC04/recovery/` and
`evidence/AC04/post_recovery_checkpoints.json`: the pre-savepoint job completed
28 checkpoints (2 failed, tolerated), and the resumed job restored 1 savepoint
and completed 57 checkpoints (1 failed, tolerated). Runtime details are in
`docs/STREAMING_PROCESSING_REPORT.md` and `docs/STREAMING_RECOVERY_REPORT.md`.

`late_event_count` in emitted metric rows is `null` because expired late records
are preserved on the separate `traffic.events.late` topic rather than written
back into previously emitted window rows. This split representation is
documented in the product contract.

## 5. Outcome accounting and no silent discard

Every produced record has an observable terminal route:

- invalid → `traffic.events.invalid` (raw payload preserved verbatim);
- duplicate → `traffic.events.duplicate` (raw payload preserved);
- expired late → `traffic.events.late` (raw payload preserved);
- contributing first-seen event → included in a `traffic.window.metrics` window row;
- valid first-seen event in the still-open final window when a finite replay ends
  → retained in checkpointed window state, counted explicitly as the open-window
  tail in `evidence/AC04/streaming_summary.json` (not silently dropped).

The reconciliation equation recorded in the summary is:

```
produced_acked = invalid + duplicate + late + contributing_window_events
                 + accepted_buffered_open_window
```

Genuine events and injected test records are counted separately; eight labelled
injections cover valid out-of-order (within watermark), duplicate `event_id`,
expired late, malformed JSON, missing required field, invalid timestamp, negative
numeric traffic value, and non-integer numeric traffic value. The post-recovery
duplicate re-send repeats genuine event at Silver offset 0 to prove dedupe state
survives savepoint restore.

## 6. Read-back, staging and product boundary

`src/streaming/materialize_metrics.py` consumes the metrics and side topics from
the beginning with a fresh manual-assignment consumer (`group_id=None`, explicit
partition `assign`, `beginning_offsets`, `seek`, poll until two consecutive
empty polls) to avoid kafka-python-ng consumer-group descriptor errors on the
small single-broker run. It writes JSONL/Parquet/CSV read-back artifacts under
`outputs/streaming/`, and collapses at-least-once duplicate emissions per
`(road_id, window_start_utc)` while reporting how many were collapsed and
whether they were exact copies or aggregate updates.

Read-back evidence records each output topic's beginning offset, end offset,
and retained message count. `src/streaming/build_streaming_summary.py` rejects
the summary unless every output-topic beginning offset is 0 (proving Kafka
retention did not delete historical records) and retained messages equal the
read-back count. In the verified run all five topics show beginning offsets 0
and total retained counts: metrics 13,000; invalid 5; late 1; duplicate 2.

The staging Parquet is copied to `outputs/streaming/gold_staging/` and uploaded
to **HDFS `/gold/staging/streaming/traffic_window_metrics_v1/traffic_window_metrics_v1.parquet`**,
then read back and SHA-256 verified. This is a durable Gold staging artifact
only. The verified batch products under `/gold/products/traffic_hourly_v1`,
`/gold/products/traffic_features_v1`, and `/gold/products/tlc_daily_zone_v1`
are not touched, and `traffic_window_metrics_v1` is **not** published as a
completed T07 product in this phase.

## 7. Recovery architecture

Recovery is tested with `scripts/56_recovery_test.ps1` and is proven by state,
not by a container restart:

1. Confirm completed checkpoints via Flink REST and files under the named
   checkpoint volume.
2. Trigger a savepoint, then cancel the job (savepoint retained).
3. Stop Kafka, run the producer, and record its nonzero exit and error log.
4. Restart Kafka; snapshot metrics/duplicate end offsets while Flink is down.
5. Produce 1,000 new genuine Silver events (offsets 12000–12999) while Flink is down.
6. Resume the job from the savepoint path.
7. Poll Kafka until new window metrics appear beyond the pre-resume offset and
   verify new rows fall in the backfill event-time range (continued processing).
8. Re-send genuine Silver event 0; verify it is routed to the duplicate topic
   from restored dedupe state.
9. Materialize final Kafka read-back and build `evidence/AC04/streaming_summary.json`.

Detailed measured results are in `docs/STREAMING_PROCESSING_REPORT.md` and
`docs/STREAMING_RECOVERY_REPORT.md`; raw artifacts are under `evidence/AC04/`
(with the recovery subset mirrored to `evidence/AC08/recovery/`). Recovery
restores Flink state and Kafka offsets from the savepoint; it is not proven by
a container restart alone, and the at-least-once sink boundary remains in force.
