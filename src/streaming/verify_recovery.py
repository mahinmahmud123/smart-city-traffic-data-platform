#!/usr/bin/env python3
"""Snapshot Kafka offsets and verify post-recovery streaming output.

Two small subcommands support ``scripts/56_recovery_test.ps1``:

``snapshot``
    Record per-partition end offsets for the metrics and side topics just
    before the Flink job is resumed from the savepoint.

``verify``
    Compare current end offsets with the snapshot, read only the *new*
    records, and prove that (a) the resumed job emitted new window metrics
    after the savepoint resume and (b) the event re-sent after recovery was
    routed to the duplicate side topic.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from kafka import KafkaConsumer, TopicPartition


def utc_now() -> str:
    """Return an ISO-8601 UTC timestamp."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def end_offsets(bootstrap: str, topics: list[str]) -> dict[str, dict[int, int]]:
    """Return per-partition end offsets for each requested topic."""
    consumer = KafkaConsumer(bootstrap_servers=bootstrap, group_id=None, enable_auto_commit=False)
    result: dict[str, dict[int, int]] = {}
    try:
        for topic in topics:
            partitions = sorted(consumer.partitions_for_topic(topic) or set())
            offsets: dict[int, int] = {}
            for partition in partitions:
                tp = TopicPartition(topic, partition)
                offsets[partition] = int(consumer.end_offsets([tp])[tp])
            result[topic] = offsets
    finally:
        consumer.close()
    return result


def read_from_offsets(
    bootstrap: str,
    topic: str,
    start_offsets: dict[int, int],
    idle_ms: int = 5000,
    max_seconds: int = 120,
) -> list[dict]:
    """Read records at or after ``start_offsets`` per partition."""
    consumer = KafkaConsumer(
        bootstrap_servers=bootstrap,
        group_id=None,
        enable_auto_commit=False,
        value_deserializer=lambda payload: payload.decode("utf-8", errors="replace"),
        request_timeout_ms=30_000,
    )
    messages: list[dict] = []
    try:
        tps = [TopicPartition(topic, int(p)) for p in sorted(start_offsets)]
        consumer.assign(tps)
        for tp in tps:
            consumer.seek(tp, int(start_offsets[tp.partition]))
        started = datetime.now().timestamp()
        empty_polls = 0
        while datetime.now().timestamp() - started < max_seconds:
            batch = consumer.poll(timeout_ms=idle_ms, max_records=5000)
            if not batch:
                empty_polls += 1
                if empty_polls >= 2:
                    break
                continue
            empty_polls = 0
            for records in batch.values():
                for record in records:
                    try:
                        value = json.loads(record.value)
                    except json.JSONDecodeError:
                        value = {"_raw": record.value, "_parse_error": True}
                    messages.append(
                        {
                            "topic": topic,
                            "partition": record.partition,
                            "offset": record.offset,
                            "value": value,
                        }
                    )
    finally:
        consumer.close()
    return messages


def cmd_snapshot(args: argparse.Namespace) -> int:
    """Write a per-partition end-offset snapshot."""
    topics = [topic.strip() for topic in args.topics.split(",") if topic.strip()]
    snapshot = end_offsets(args.bootstrap, topics)
    document = {
        "generated_at_utc": utc_now(),
        "bootstrap": args.bootstrap,
        "topics": {
            topic: {
                "partitions": {str(partition): offset for partition, offset in sorted(offsets.items())},
                "total_end_offset": sum(offsets.values()),
            }
            for topic, offsets in snapshot.items()
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(document, indent=2, sort_keys=True))
    return 0


def _floor_to_five_minutes(value: str) -> str:
    """Floor an ISO-8601 UTC timestamp to the enclosing five-minute boundary."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    floored = parsed.replace(minute=(parsed.minute // 5) * 5, second=0, microsecond=0)
    return floored.isoformat().replace("+00:00", "Z")


def cmd_verify(args: argparse.Namespace) -> int:
    """Verify post-resume metrics and duplicate routing from Kafka."""
    pre_document = json.loads(args.pre_offsets.read_text(encoding="utf-8"))
    pre_topics = pre_document["topics"]
    backfill = json.loads(args.backfill_summary.read_text(encoding="utf-8"))
    duplicate_summary = json.loads(args.duplicate_summary.read_text(encoding="utf-8"))
    metrics_topic = args.metrics_topic
    duplicate_topic = args.duplicate_topic
    topics = [metrics_topic, duplicate_topic]

    current = end_offsets(args.bootstrap, topics)
    pre_metrics = {int(k): int(v) for k, v in pre_topics[metrics_topic]["partitions"].items()}
    pre_duplicates = {int(k): int(v) for k, v in pre_topics[duplicate_topic]["partitions"].items()}
    current_metrics = {str(p): off for p, off in sorted(current[metrics_topic].items())}
    current_duplicates = {str(p): off for p, off in sorted(current[duplicate_topic].items())}

    new_metric_messages = read_from_offsets(args.bootstrap, metrics_topic, pre_metrics)
    metric_rows = [
        m for m in new_metric_messages
        if isinstance(m["value"], dict) and not m["value"].get("_parse_error")
    ]
    distinct_rows: dict[tuple[str, str], dict] = {}
    for message in metric_rows:
        value = message["value"]
        distinct_rows[(value["road_id"], value["window_start_utc"])] = value

    backfill_start = backfill.get("genuine_event_time_range", ["", ""])[0]
    backfill_end = backfill.get("genuine_event_time_range", ["", ""])[1]
    window_lower = _floor_to_five_minutes(backfill_start) if backfill_start else ""
    matching = [
        row for (road_id, start), row in distinct_rows.items()
        if window_lower and backfill_end and window_lower <= start <= backfill_end
    ]

    new_duplicate_messages = read_from_offsets(args.bootstrap, duplicate_topic, pre_duplicates)
    resent_event_id = duplicate_summary.get("first_genuine_event_id")
    resent_matches = []
    for message in new_duplicate_messages:
        value = message["value"]
        if isinstance(value, dict) and value.get("event_id") == resent_event_id:
            resent_matches.append(message)

    metrics_grew = sum(current[metrics_topic].values()) > sum(pre_metrics.values())
    duplicates_grew = sum(current[duplicate_topic].values()) > sum(pre_duplicates.values())
    passed = bool(
        metrics_grew
        and len(distinct_rows) >= 1
        and len(matching) >= 1
        and duplicates_grew
        and len(resent_matches) >= 1
    )
    document = {
        "generated_at_utc": utc_now(),
        "bootstrap": args.bootstrap,
        "passed": passed,
        "pre_resume_offsets": {
            metrics_topic: pre_topics[metrics_topic],
            duplicate_topic: pre_topics[duplicate_topic],
        },
        "current_offsets": {
            metrics_topic: {
                "partitions": current_metrics,
                "total_end_offset": sum(current[metrics_topic].values()),
            },
            duplicate_topic: {
                "partitions": current_duplicates,
                "total_end_offset": sum(current[duplicate_topic].values()),
            },
        },
        "new_metrics_messages_after_resume": len(new_metric_messages),
        "new_distinct_window_rows_after_resume": len(distinct_rows),
        "backfill_event_time_range": [backfill_start, backfill_end],
        "backfill_window_lower_bound_utc": window_lower,
        "new_window_rows_within_backfill_range": len(matching),
        "new_window_rows_sample": sorted(
            matching, key=lambda row: (row["window_start_utc"], row["road_id"])
        )[:5],
        "new_duplicate_messages_after_resume": len(new_duplicate_messages),
        "resent_event_id": resent_event_id,
        "resent_event_routed_to_duplicate_topic_count": len(resent_matches),
        "duplicate_routing_confirmed": len(resent_matches) >= 1,
        "metrics_growth_confirmed": metrics_grew and len(matching) >= 1,
        "checkpoint_note": "State/offset restore is proven by the savepoint resume and post-resume backlog output.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(document, indent=2, sort_keys=True))
    return 0 if passed else 1


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    snapshot = subparsers.add_parser("snapshot")
    snapshot.add_argument("--bootstrap", default="localhost:29092")
    snapshot.add_argument("--topics", default="traffic.window.metrics,traffic.events.duplicate")
    snapshot.add_argument("--output", type=Path, required=True)
    snapshot.set_defaults(func=cmd_snapshot)

    verify = subparsers.add_parser("verify")
    verify.add_argument("--bootstrap", default="localhost:29092")
    verify.add_argument("--metrics-topic", default="traffic.window.metrics")
    verify.add_argument("--duplicate-topic", default="traffic.events.duplicate")
    verify.add_argument("--pre-offsets", type=Path, required=True)
    verify.add_argument("--backfill-summary", type=Path, required=True)
    verify.add_argument("--duplicate-summary", type=Path, required=True)
    verify.add_argument("--output", type=Path, required=True)
    verify.set_defaults(func=cmd_verify)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
