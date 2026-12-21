# Streaming Design

## 1. Purpose

Replay historical traffic records through Kafka and process them with PyFlink
using **event time**, not wall-clock ingestion time. The stream demonstrates
windowing, deduplication, invalid routing, late-data handling, checkpointing, and
savepoint recovery.

## 2. Topics

| Topic | Partitions | Content |
|---|---|---|
| `traffic.events` | 3 | Normal replay events + labelled test cases |
| `traffic.window.metrics` | 3 | Five-minute window aggregates |
| `traffic.events.invalid` | 3 | Malformed / semantically invalid events |
| `traffic.events.late` | 3 | Events later than the allowed lateness |
| `traffic.events.duplicate` | 3 | Events whose `event_id` was already seen |

Topics are created explicitly with replication factor 1 (single broker),
auto-create disabled, and `retention.ms=-1` so historical event-time output
records are not removed by Kafka's default time-based retention.

## 3. Event schema

```json
{
  "event_id": "uci-silver-9ee20f860de19278da84",
  "source_id": "uci_metro_traffic",
  "source_offset": 0,
  "road_id": "I94-WB",
  "event_time": "2012-10-02T15:00:00Z",
  "source_timestamp": "2012-10-02 09:00:00",
  "source_timezone": "CST fixed UTC-06:00 interpretation; original timestamp retained",
  "traffic_count": 5545,
  "source_label": "historical_source_replay",
  "is_injected_test_record": false
}
```

- `event_time` is the original UCI timestamp converted with a fixed UTC−06:00
  interpretation. It is **not** replaced with the time of replay.
- `source_label` must be `historical_source_replay`.
- Injected cases set `is_injected_test_record=true` and carry a `test_case` name.

## 4. Pipeline stages

```
KafkaSource (earliest, group sctp-flink-windows)
        │
        ▼
ValidateTrafficEvent  ── invalid ──► traffic.events.invalid
        │
        ▼
key_by(event_id) → DeduplicateByEventId (ValueState<Boolean>)
        │                         └── duplicate ──► traffic.events.duplicate
        ▼ first
assign watermarks: bounded out-of-orderness 60 s, idleness 5 s
        │
        ▼
key_by(road_id) → TumblingEventTimeWindows(5 min)
        allowed lateness 120 s
        side output: too-late events ──► traffic.events.late
        │
        ▼
AggregateWindow ──► traffic.window.metrics
```

## 5. Validation rules

An event is invalid when any of the following holds:

- not a JSON object;
- `event_id` or `road_id` missing/blank;
- `source_label` is not `historical_source_replay`;
- `event_time` is missing, unparseable, or has no UTC offset;
- `traffic_count` is missing, non-integer, or negative.

Invalid payloads are preserved verbatim on the invalid topic for inspection.

## 6. Deduplication semantics

- State is keyed by `event_id` and stores a boolean `seen` flag.
- The first occurrence is aggregated; later occurrences are routed to the
  duplicate topic.
- State is included in checkpoints. On savepoint recovery, previously seen ids
  remain suppressed, so replay after restart cannot double-count.
- The assessed replay is finite; a production job would add state TTL. This is
  documented rather than hidden.

## 7. Late-data policy

- Watermarks advance with 60 seconds of bounded out-of-orderness.
- Windows wait 120 seconds of allowed lateness.
- Events older than that are emitted to the late side output and **not** added
  back into emitted window rows.
- `late_event_count` is therefore `null` by contract, not a fabricated zero.

## 8. Checkpoints and recovery

- Checkpoint interval: 10 seconds; timeout 300 seconds; min pause 5 seconds;
  3 tolerable failed checkpoints.
- State backend: `hashmap`; checkpoint storage:
  `file:///opt/flink/checkpoints` on named volume
  `sctp-student_flink_checkpoints`.
- Savepoints: `file:///opt/flink/savepoints`.
- Externalised checkpoint retention: `RETAIN_ON_CANCELLATION`.
- Kafka source commits offsets on checkpoint.

Recovery test (`scripts/56_recovery_test.ps1`):

1. Record the running job id.
2. Trigger a savepoint.
3. Cancel the job, retaining the savepoint.
4. Stop Kafka; assert the producer fails (recorded evidence).
5. Restart Kafka; produce 1,000 additional genuine events while Flink is down.
6. Resume from the savepoint.
7. Confirm the job is running again.
8. Re-send an event id processed before the savepoint; confirm it is routed to
   the duplicate topic.

## 9. Delivery boundary

- Kafka sink: `DeliveryGuarantee.AT_LEAST_ONCE`.
- Duplicate emissions are therefore possible after a failure.
- The read-back step collapses duplicate emissions on
  `(road_id, window_start_utc)` and records the number collapsed.
- **No end-to-end exactly-once claim is made.** A transactional sink plus
  idempotent external consumers would be required for that claim.

## 10. Historical replay disclosure

The stream is a replay, not live traffic. Every event is labelled
`historical_source_replay`, and injected records are labelled separately. This
prevents screenshots or Kafka contents from being mistaken for a live feed.
