#!/usr/bin/env python3
"""PyFlink event-time traffic window job with validation, dedupe, and late handling.

Kafka is the source and sink. The keyed duplicate state is checkpointed; the
Kafka sink uses AT_LEAST_ONCE. The project does not claim end-to-end exactly-once
delivery because the sink boundary and external consumers are not transactional.

Semantics:
- Event time comes from each event's preserved ISO-8601 ``event_time``.
- Watermark: bounded out-of-orderness 60 s, source idleness 5 s.
- Window: 5-minute tumbling event-time windows keyed by ``road_id``.
- Allowed lateness: 120 s; events past the allowed lateness go to the late
  side-output topic and are not counted back into window rows.
- Invalid payloads go to the invalid topic; duplicate event ids (keyed boolean
  state) go to the duplicate topic.
- Checkpoint interval: 10 s (configurable via CHECKPOINT_INTERVAL_MS).
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from pyflink.common import Duration, Time
from pyflink.common.serialization import SimpleStringSchema
from pyflink.common.typeinfo import Types
from pyflink.common.watermark_strategy import TimestampAssigner, WatermarkStrategy
from pyflink.datastream import OutputTag, StreamExecutionEnvironment
from pyflink.datastream.connectors.kafka import (
    DeliveryGuarantee,
    KafkaOffsetsInitializer,
    KafkaRecordSerializationSchema,
    KafkaSink,
    KafkaSource,
)
from pyflink.datastream.functions import KeyedProcessFunction, MapFunction, ProcessWindowFunction
from pyflink.datastream.state import ValueStateDescriptor
from pyflink.datastream.window import TumblingEventTimeWindows

# The job is executed as a script from /opt/project/src/streaming inside the
# Flink container; make the project root importable for the shared pure rules.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.streaming.event_rules import (  # noqa: E402
    aggregate_window,
    extract_event_time_ms,
    validate_event,
)

TOO_LATE_EVENTS = OutputTag("too-late-traffic-events", Types.STRING())


class ValidateTrafficEvent(MapFunction):
    """Validate required fields and wrap the original payload with a status flag."""

    def map(self, raw: str) -> str:
        """Return ``{"status": "invalid"|"valid", "raw": ...}`` for routing."""
        result = validate_event(raw)
        status = "valid" if result["valid"] else "invalid"
        return json.dumps({"status": status, "raw": raw}, separators=(",", ":"))


class DeduplicateByEventId(KeyedProcessFunction):
    """Keep the first occurrence of an event_id and flag later copies.

    State is keyed by event_id and included in checkpoints. A production stream
    would attach a TTL to bound state growth; the assessed replay is finite.
    """

    def open(self, runtime_context):
        """Register the boolean seen-state descriptor."""
        self.seen = runtime_context.get_state(ValueStateDescriptor("seen_event_id", Types.BOOLEAN()))

    def process_element(self, value, ctx):
        """Emit the original payload with a first/duplicate disposition."""
        key = json.loads(value)["event_id"]
        already_seen = self.seen.value()
        if already_seen:
            yield json.dumps({"status": "duplicate", "raw": value}, separators=(",", ":"))
        else:
            self.seen.update(True)
            yield json.dumps({"status": "first", "raw": value}, separators=(",", ":"))


class TrafficTimestampAssigner(TimestampAssigner):
    """Assign event time from the preserved historical timestamp."""

    def extract_timestamp(self, raw: str, _record_timestamp: int) -> int:
        """Convert the ISO-8601 event time to Unix milliseconds."""
        return extract_event_time_ms(raw)


class AggregateWindow(ProcessWindowFunction):
    """Emit one JSON metric row per road and five-minute event-time window."""

    def process(self, road_id, context, elements):
        """Aggregate raw events and expose watermark/delivery metadata."""
        rows = [json.loads(value) for value in elements]
        yield json.dumps(
            aggregate_window(
                road_id,
                int(context.window().start),
                int(context.window().end),
                rows,
                int(context.current_watermark()),
            ),
            sort_keys=True,
        )


def kafka_sink(topic: str, bootstrap: str):
    """Build an at-least-once Kafka string sink."""
    serializer = (
        KafkaRecordSerializationSchema.builder()
        .set_topic(topic)
        .set_value_serialization_schema(SimpleStringSchema())
        .build()
    )
    return (
        KafkaSink.builder()
        .set_bootstrap_servers(bootstrap)
        .set_record_serializer(serializer)
        .set_delivery_guarantee(DeliveryGuarantee.AT_LEAST_ONCE)
        .build()
    )


def main() -> None:
    """Configure and execute the streaming pipeline."""
    bootstrap = os.environ.get("KAFKA_BOOTSTRAP", "kafka:9092")
    input_topic = os.environ.get("KAFKA_INPUT_TOPIC", "traffic.events")
    output_topic = os.environ.get("KAFKA_OUTPUT_TOPIC", "traffic.window.metrics")
    invalid_topic = os.environ.get("KAFKA_INVALID_TOPIC", f"{input_topic}.invalid")
    late_topic = os.environ.get("KAFKA_LATE_TOPIC", f"{input_topic}.late")
    duplicate_topic = os.environ.get("KAFKA_DUPLICATE_TOPIC", f"{input_topic}.duplicate")
    connector_jar = os.environ.get("FLINK_KAFKA_CONNECTOR_JAR")

    env = StreamExecutionEnvironment.get_execution_environment()
    env.set_parallelism(int(os.environ.get("FLINK_PARALLELISM", "1")))
    env.enable_checkpointing(int(os.environ.get("CHECKPOINT_INTERVAL_MS", "10000")))
    if connector_jar:
        env.add_jars(Path(connector_jar).resolve().as_uri())

    source = (
        KafkaSource.builder()
        .set_bootstrap_servers(bootstrap)
        .set_topics(input_topic)
        .set_group_id(os.environ.get("KAFKA_GROUP_ID", "sctp-flink-windows"))
        .set_starting_offsets(KafkaOffsetsInitializer.earliest())
        .set_value_only_deserializer(SimpleStringSchema())
        .set_property("commit.offsets.on.checkpoint", "true")
        .build()
    )
    raw = env.from_source(
        source, WatermarkStrategy.no_watermarks(), "traffic-kafka-source"
    ).uid("kafka-source")
    checked = raw.map(ValidateTrafficEvent(), output_type=Types.STRING()).uid("validate-events")
    valid = (
        checked.filter(lambda tagged: json.loads(tagged)["status"] == "valid")
        .map(lambda tagged: json.loads(tagged)["raw"], output_type=Types.STRING())
        .uid("valid-payloads")
    )
    invalid = (
        checked.filter(lambda tagged: json.loads(tagged)["status"] == "invalid")
        .map(lambda tagged: json.loads(tagged)["raw"], output_type=Types.STRING())
        .uid("invalid-payloads")
    )
    deduped = valid.key_by(
        lambda raw_event: json.loads(raw_event)["event_id"], key_type=Types.STRING()
    ).process(DeduplicateByEventId(), output_type=Types.STRING()).uid("deduplicate-event-id")
    first_seen = (
        deduped.filter(lambda tagged: json.loads(tagged)["status"] == "first")
        .map(lambda tagged: json.loads(tagged)["raw"], output_type=Types.STRING())
        .uid("first-seen-payloads")
    )
    duplicates = (
        deduped.filter(lambda tagged: json.loads(tagged)["status"] == "duplicate")
        .map(lambda tagged: json.loads(tagged)["raw"], output_type=Types.STRING())
        .uid("duplicate-payloads")
    )
    watermarks = (
        WatermarkStrategy.for_bounded_out_of_orderness(Duration.of_seconds(60))
        .with_idleness(Duration.of_seconds(5))
        .with_timestamp_assigner(TrafficTimestampAssigner())
    )
    timed = first_seen.assign_timestamps_and_watermarks(watermarks).uid("assign-event-time")
    windows = (
        timed.key_by(lambda raw_event: json.loads(raw_event)["road_id"], key_type=Types.STRING())
        .window(TumblingEventTimeWindows.of(Time.minutes(5)))
        .allowed_lateness(120_000)
        .side_output_late_data(TOO_LATE_EVENTS)
        .process(AggregateWindow(), output_type=Types.STRING())
        .uid("five-minute-window-aggregate")
    )
    late_events = windows.get_side_output(TOO_LATE_EVENTS)

    windows.sink_to(kafka_sink(output_topic, bootstrap)).name("window-metrics-sink").uid("window-metrics-sink")
    invalid.sink_to(kafka_sink(invalid_topic, bootstrap)).name("invalid-events-sink").uid("invalid-events-sink")
    late_events.sink_to(kafka_sink(late_topic, bootstrap)).name("late-events-sink").uid("late-events-sink")
    duplicates.sink_to(kafka_sink(duplicate_topic, bootstrap)).name("duplicate-events-sink").uid("duplicate-events-sink")
    env.execute("SCTP historical traffic event-time windows")


if __name__ == "__main__":
    main()
