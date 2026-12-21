#!/usr/bin/env python3
"""Materialize Flink window metrics and side-topic evidence from Kafka.

Kafka is read from each partition's beginning offset with manual assignment,
so this script is a repeatable read-back step rather than a stateful production
consumer. Duplicate sink emissions are collapsed to the last observation per
(road_id, window_start) grain and the collapse is reported explicitly.

The materialized Parquet is written to a local staging file and uploaded to a
dedicated HDFS staging directory (never to the verified ``/gold/products``
product paths owned by the batch publication step).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from kafka import KafkaConsumer, TopicPartition

from src.streaming.hdfs_io import hdfs_file_sha256, upload_file_to_hdfs


def utc_now() -> str:
    """Return an ISO-8601 UTC timestamp."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def consume_topic(bootstrap: str, topic: str, idle_seconds: int = 8, max_seconds: int = 180) -> list[dict]:
    """Read all currently retained JSON messages from a topic.

    Manual partition assignment is used instead of a transient consumer group
    so read-back is deterministic from each partition's beginning offset and
    does not depend on group-coordinator rebalances.
    """
    consumer = KafkaConsumer(
        bootstrap_servers=bootstrap,
        group_id=None,
        enable_auto_commit=False,
        value_deserializer=lambda payload: payload.decode("utf-8", errors="replace"),
        request_timeout_ms=30_000,
        fetch_max_bytes=10 * 1024 * 1024,
        max_partition_fetch_bytes=10 * 1024 * 1024,
    )
    messages: list[dict] = []
    try:
        partitions = sorted(consumer.partitions_for_topic(topic) or set())
        if not partitions:
            return messages
        topic_partitions = [TopicPartition(topic, partition) for partition in partitions]
        consumer.assign(topic_partitions)
        beginning = consumer.beginning_offsets(topic_partitions)
        for topic_partition in topic_partitions:
            consumer.seek(topic_partition, int(beginning[topic_partition]))
        deadline = datetime.now().timestamp() + max_seconds
        empty_polls = 0
        while datetime.now().timestamp() < deadline:
            batch = consumer.poll(timeout_ms=min(idle_seconds * 1000, 5000), max_records=5000)
            if not batch:
                empty_polls += 1
                if empty_polls >= 2:
                    break
                continue
            empty_polls = 0
            for records in batch.values():
                for record in records:
                    raw = record.value
                    try:
                        parsed = json.loads(raw)
                    except json.JSONDecodeError:
                        parsed = {"_raw": raw, "_parse_error": True}
                    messages.append(
                        {
                            "topic": topic,
                            "partition": record.partition,
                            "offset": record.offset,
                            "kafka_timestamp_ms": record.timestamp,
                            "value": parsed,
                        }
                    )
            if len(messages) >= 200_000:
                break
    finally:
        consumer.close()
    return messages


def topic_offsets(bootstrap: str, topics: list[str]) -> dict[str, int]:
    """Return end offsets per topic (useful as an independent record count)."""
    consumer = KafkaConsumer(bootstrap_servers=bootstrap, group_id=None, enable_auto_commit=False)
    result: dict[str, int] = {}
    try:
        for topic in topics:
            partitions = consumer.partitions_for_topic(topic) or set()
            total = 0
            for partition in partitions:
                end = consumer.end_offsets([TopicPartition(topic, partition)])
                total += sum(end.values())
            result[topic] = total
    finally:
        consumer.close()
    return result


def topic_bounds(bootstrap: str, topics: list[str]) -> dict[str, dict[str, int]]:
    """Return beginning/end offset totals and retained message counts per topic."""
    consumer = KafkaConsumer(bootstrap_servers=bootstrap, group_id=None, enable_auto_commit=False)
    result: dict[str, dict[str, int]] = {}
    try:
        for topic in topics:
            partitions = sorted(consumer.partitions_for_topic(topic) or set())
            topic_partitions = [TopicPartition(topic, partition) for partition in partitions]
            beginning = consumer.beginning_offsets(topic_partitions) if topic_partitions else {}
            end = consumer.end_offsets(topic_partitions) if topic_partitions else {}
            beginning_total = sum(int(beginning[tp]) for tp in topic_partitions)
            end_total = sum(int(end[tp]) for tp in topic_partitions)
            result[topic] = {
                "beginning_offset_total": beginning_total,
                "end_offset_total": end_total,
                "retained_messages": end_total - beginning_total,
            }
    finally:
        consumer.close()
    return result


def _event_id_from_message(message: dict) -> str | None:
    """Extract an event_id from a side-topic message when it is valid JSON."""
    value = message.get("value")
    if isinstance(value, dict) and "_parse_error" not in value:
        event_id = value.get("event_id")
        if isinstance(event_id, str):
            return event_id
    raw = value.get("_raw") if isinstance(value, dict) else None
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return None
        if isinstance(parsed, dict) and isinstance(parsed.get("event_id"), str):
            return parsed["event_id"]
    return None


def _invalid_breakdown(messages: list[dict]) -> dict[str, int]:
    """Classify invalid messages by their labelled test case or structural error."""
    counts: Counter[str] = Counter()
    for message in messages:
        value = message.get("value")
        if not isinstance(value, dict) or value.get("_parse_error"):
            counts["malformed_json"] += 1
            continue
        test_case = value.get("test_case")
        if isinstance(test_case, str) and test_case:
            counts[test_case] += 1
        else:
            counts["unlabelled_invalid"] += 1
    return dict(sorted(counts.items()))


def _sha256(path: Path) -> str:
    """Return the SHA-256 hex digest of one file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    """Parse options, consume evidence, and write metric/read-back artifacts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap", default="localhost:29092")
    parser.add_argument("--metrics-topic", default="traffic.window.metrics")
    parser.add_argument("--invalid-topic", default="traffic.events.invalid")
    parser.add_argument("--late-topic", default="traffic.events.late")
    parser.add_argument("--duplicate-topic", default="traffic.events.duplicate")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--staging-hdfs", default="/gold/staging/streaming/traffic_window_metrics_v1")
    parser.add_argument("--namenode-container", default="sctp-student-namenode-1")
    parser.add_argument("--skip-hdfs-upload", action="store_true")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    if "/gold/products" in args.staging_hdfs.replace("\\", "/"):
        raise ValueError("Streaming staging must not target verified /gold/products paths")

    metric_messages = consume_topic(args.bootstrap, args.metrics_topic)
    invalid_messages = consume_topic(args.bootstrap, args.invalid_topic, idle_seconds=4)
    late_messages = consume_topic(args.bootstrap, args.late_topic, idle_seconds=4)
    duplicate_messages = consume_topic(args.bootstrap, args.duplicate_topic, idle_seconds=4)

    metrics_path = args.output_dir / "traffic_window_metrics.jsonl"
    with metrics_path.open("w", encoding="utf-8") as stream:
        for message in metric_messages:
            stream.write(json.dumps(message, sort_keys=True) + "\n")

    for name, messages in (
        ("invalid", invalid_messages),
        ("late", late_messages),
        ("duplicate", duplicate_messages),
    ):
        (args.output_dir / f"{name}_events.jsonl").write_text(
            "\n".join(json.dumps(message, sort_keys=True) for message in messages) + ("\n" if messages else ""),
            encoding="utf-8",
        )

    raw_records: list[dict] = []
    for message in metric_messages:
        value = message["value"]
        if not isinstance(value, dict) or value.get("_parse_error"):
            continue
        record = dict(value)
        record["_partition"] = message["partition"]
        record["_offset"] = message["offset"]
        raw_records.append(record)

    frame = pd.DataFrame(raw_records)
    duplicate_emissions = 0
    rows_with_reemission = 0
    exact_duplicate_emissions = 0
    updated_rows = 0
    if not frame.empty:
        required = {
            "road_id", "window_start_utc", "window_end_utc", "event_count",
            "traffic_count_total", "late_event_count", "late_data_policy",
            "source_label", "watermark_ms", "engine_status", "product_version",
            "delivery_guarantee",
        }
        missing = sorted(required - set(frame.columns))
        if missing:
            raise ValueError(f"Window metric contract is missing fields: {missing}")
        before = len(frame)
        grain = ["road_id", "window_start_utc"]
        grouped = frame.groupby(grain)
        rows_with_reemission = int(sum(len(group) > 1 for _, group in grouped))
        for _, group in grouped:
            if len(group) > 1:
                variants = group[["event_count", "traffic_count_total"]].drop_duplicates()
                if len(variants) > 1:
                    updated_rows += 1
                else:
                    exact_duplicate_emissions += len(group) - 1
        frame = frame.sort_values(["watermark_ms", "_offset"]).drop_duplicates(
            subset=grain, keep="last"
        )
        duplicate_emissions = before - len(frame)
        frame["late_event_count"] = None
        frame["materialized_at_utc"] = utc_now()
        frame = frame.drop(columns=["_partition", "_offset"])
        frame = frame.sort_values(["window_start_utc", "road_id"]).reset_index(drop=True)
        parquet_path = args.output_dir / "traffic_window_metrics_v1.parquet"
        frame.to_parquet(parquet_path, index=False)
        frame.head(200).to_csv(args.output_dir / "traffic_window_metrics_v1_sample.csv", index=False)

        staging_dir = args.output_dir / "gold_staging"
        staging_dir.mkdir(parents=True, exist_ok=True)
        staging_path = staging_dir / "traffic_window_metrics_v1.parquet"
        shutil.copy2(parquet_path, staging_path)
    else:
        parquet_path = None
        staging_path = None

    hdfs_staging: dict = {"uploaded": False}
    if not args.skip_hdfs_upload and staging_path is not None:
        hdfs_path = upload_file_to_hdfs(
            staging_path,
            args.staging_hdfs,
            args.namenode_container,
            hdfs_filename="traffic_window_metrics_v1.parquet",
        )
        local_sha = _sha256(staging_path)
        readback_path, readback_sha, readback_size = hdfs_file_sha256(
            hdfs_path,
            args.output_dir / "hdfs_readback",
            args.namenode_container,
        )
        hdfs_staging = {
            "uploaded": True,
            "hdfs_path": hdfs_path,
            "local_staging_path": str(staging_path),
            "sha256": local_sha,
            "size_bytes": staging_path.stat().st_size,
            "readback_local_path": str(readback_path),
            "readback_sha256": readback_sha,
            "readback_size_bytes": readback_size,
            "readback_matches": local_sha == readback_sha,
        }
        if local_sha != readback_sha:
            raise RuntimeError(f"HDFS staging read-back hash mismatch for {hdfs_path}")

    bounds = topic_bounds(
        args.bootstrap,
        [args.metrics_topic, args.invalid_topic, args.late_topic, args.duplicate_topic],
    )
    end_offsets = {topic: item["end_offset_total"] for topic, item in bounds.items()}
    beginning_offsets = {topic: item["beginning_offset_total"] for topic, item in bounds.items()}
    retained_messages = {topic: item["retained_messages"] for topic, item in bounds.items()}
    evidence = {
        "generated_at_utc": utc_now(),
        "bootstrap": args.bootstrap,
        "metrics_topic": args.metrics_topic,
        "metrics_messages_read": len(metric_messages),
        "distinct_window_rows": len(frame) if not frame.empty else 0,
        "duplicate_at_least_once_emissions_collapsed": duplicate_emissions,
        "window_rows_with_multiple_emissions": rows_with_reemission,
        "window_rows_updated_by_reemission": updated_rows,
        "exact_duplicate_emissions_collapsed": exact_duplicate_emissions,
        "invalid_messages_read": len(invalid_messages),
        "invalid_breakdown": _invalid_breakdown(invalid_messages),
        "late_messages_read": len(late_messages),
        "late_event_ids": [eid for eid in (_event_id_from_message(m) for m in late_messages) if eid],
        "duplicate_messages_read": len(duplicate_messages),
        "duplicate_event_ids": [
            eid for eid in (_event_id_from_message(m) for m in duplicate_messages) if eid
        ],
        "sum_event_count_in_window_rows": int(frame["event_count"].sum()) if not frame.empty else 0,
        "sum_traffic_count_total": int(frame["traffic_count_total"].sum()) if not frame.empty else 0,
        "window_start_range_utc": (
            [str(frame["window_start_utc"].min()), str(frame["window_start_utc"].max())]
            if not frame.empty else []
        ),
        "road_ids": sorted(frame["road_id"].unique().tolist()) if not frame.empty else [],
        "topic_beginning_offsets": beginning_offsets,
        "topic_end_offsets": end_offsets,
        "topic_retained_messages": retained_messages,
        "late_data_policy": (
            "Expired late events are emitted to the late topic and are not counted "
            "back into window rows; late_event_count is null by contract."
        ),
        "engine_status": "live_flink",
        "delivery_guarantee_observed": "at_least_once_kafka_sink",
        "source_label": "historical_source_replay",
        "local_parquet_path": str(parquet_path) if parquet_path else None,
        "hdfs_staging": hdfs_staging,
    }
    (args.output_dir / "streaming_evidence.json").write_text(
        json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(evidence, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
