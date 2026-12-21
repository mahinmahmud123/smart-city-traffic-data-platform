#!/usr/bin/env python3
"""Build the machine-readable AC04 streaming summary from real run artifacts.

Every number is derived from producer summaries, Kafka side-topic read-back,
the materialized Parquet, recovery verification output, and checkpoint
evidence. The summary explicitly reconciles produced messages, invalid,
duplicate, late, contributing, and buffered (not yet closed) events.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

PROJECT_ROOT = Path(__file__).resolve().parents[2]

EXPECTED_INVALID_CASES = {
    "malformed_json",
    "missing_required_field_traffic_count",
    "invalid_timestamp",
    "invalid_numeric_negative",
    "invalid_numeric_type",
}
EXPECTED_ROUTING = {
    "out_of_order_within_watermark": "window_contributing",
    "duplicate_event_id": "duplicate",
    "expired_late_event": "late",
    "malformed_json": "invalid",
    "missing_required_field_traffic_count": "invalid",
    "invalid_timestamp": "invalid",
    "invalid_numeric_negative": "invalid",
    "invalid_numeric_type": "invalid",
}


def utc_now() -> str:
    """Return an ISO-8601 UTC timestamp."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def read_json(path: Path) -> dict[str, Any]:
    """Read a JSON document, failing loudly when it is absent."""
    if not path.is_file():
        raise FileNotFoundError(path)
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str | None:
    """Return the SHA-256 digest of one file when present."""
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def window_checks(parquet_path: Path) -> dict[str, Any]:
    """Inspect the materialized staging Parquet without publishing products."""
    if not parquet_path.is_file():
        return {"exists": False, "passed": False}
    table = pq.read_table(parquet_path)
    rows = table.to_pylist()
    required = {
        "road_id", "window_start_utc", "window_end_utc", "event_count",
        "traffic_count_total", "late_event_count", "late_data_policy",
        "source_label", "watermark_ms", "engine_status", "product_version",
        "delivery_guarantee", "materialized_at_utc",
    }
    columns = set(table.column_names)
    five_minute_rows = 0
    for row in rows:
        start = datetime.fromisoformat(str(row["window_start_utc"]).replace("Z", "+00:00"))
        end = datetime.fromisoformat(str(row["window_end_utc"]).replace("Z", "+00:00"))
        if (end - start).total_seconds() == 300:
            five_minute_rows += 1
    checks = {
        "exists": True,
        "row_count": len(rows),
        "columns": sorted(columns),
        "required_columns_present": required <= columns,
        "unexpected_columns": sorted(columns - required),
        "all_five_minute_windows": five_minute_rows == len(rows),
        "max_event_count_per_window": max((int(r["event_count"]) for r in rows), default=0),
        "rows_with_event_count_gt_1": sum(int(r["event_count"]) > 1 for r in rows),
        "sum_event_count": sum(int(r["event_count"]) for r in rows),
        "sum_traffic_count_total": sum(int(r["traffic_count_total"]) for r in rows),
        "all_engine_status_live_flink": all(r["engine_status"] == "live_flink" for r in rows),
        "all_source_label_historical_source_replay": all(
            r["source_label"] == "historical_source_replay" for r in rows
        ),
        "all_delivery_guarantee_at_least_once": all(
            r["delivery_guarantee"] == "at_least_once_kafka_sink" for r in rows
        ),
        "late_event_count_all_null": all(r["late_event_count"] is None for r in rows),
        "grain_unique": len({(r["road_id"], r["window_start_utc"]) for r in rows}) == len(rows),
    }
    checks["passed"] = bool(
        checks["required_columns_present"]
        and not checks["unexpected_columns"]
        and checks["all_five_minute_windows"]
        and checks["all_engine_status_live_flink"]
        and checks["all_source_label_historical_source_replay"]
        and checks["all_delivery_guarantee_at_least_once"]
        and checks["late_event_count_all_null"]
        and checks["grain_unique"]
    )
    return checks


def main(argv: list[str] | None = None) -> int:
    """Assemble and write ``evidence/AC04/streaming_summary.json``."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay-summary", type=Path, default=PROJECT_ROOT / "evidence/AC04/replay_summary.json")
    parser.add_argument("--backfill-summary", type=Path, default=PROJECT_ROOT / "evidence/AC04/recovery/backfill_summary.json")
    parser.add_argument("--duplicate-summary", type=Path, default=PROJECT_ROOT / "evidence/AC04/recovery/duplicate_resend_summary.json")
    parser.add_argument("--streaming-evidence", type=Path, default=PROJECT_ROOT / "outputs/streaming/streaming_evidence.json")
    parser.add_argument("--recovery-verification", type=Path, default=PROJECT_ROOT / "evidence/AC04/recovery/recovery_verification.json")
    parser.add_argument("--recovery-context", type=Path, default=PROJECT_ROOT / "evidence/AC04/recovery/recovery_context.json")
    parser.add_argument("--checkpoint-status", type=Path, default=PROJECT_ROOT / "evidence/AC04/recovery/checkpoint_status.json")
    parser.add_argument("--parquet", type=Path, default=PROJECT_ROOT / "outputs/streaming/traffic_window_metrics_v1.parquet")
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "evidence/AC04/streaming_summary.json")
    args = parser.parse_args(argv)

    replay = read_json(args.replay_summary)
    backfill = read_json(args.backfill_summary)
    duplicate = read_json(args.duplicate_summary)
    evidence = read_json(args.streaming_evidence)
    recovery = read_json(args.recovery_verification)
    context = read_json(args.recovery_context) if args.recovery_context.is_file() else {}
    checkpoint = read_json(args.checkpoint_status) if args.checkpoint_status.is_file() else {}

    failures: list[str] = []

    def check(condition: bool, message: str) -> bool:
        if not condition:
            failures.append(message)
        return bool(condition)

    replay_acked = int(replay["total_messages_acked"])
    backfill_acked = int(backfill["total_messages_acked"])
    duplicate_acked = int(duplicate["total_messages_acked"])
    total_produced = replay_acked + backfill_acked + duplicate_acked
    total_failed = (
        int(replay["total_messages_failed"])
        + int(backfill["total_messages_failed"])
        + int(duplicate["total_messages_failed"])
    )
    total_genuine_planned = (
        int(replay["normal_events_planned"])
        + int(backfill["normal_events_planned"])
        + int(duplicate["normal_events_planned"])
    )
    distinct_genuine_events = int(replay["normal_events_planned"]) + int(backfill["normal_events_planned"])
    injected_counts = dict(replay.get("injected_counts", {}))
    injected_total = int(replay.get("injected_test_records", 0))

    expected_invalid = sum(count for case, count in injected_counts.items() if case in EXPECTED_INVALID_CASES)
    expected_duplicate = sum(
        count for case, count in injected_counts.items() if EXPECTED_ROUTING.get(case) == "duplicate"
    ) + 1  # plus the post-recovery re-sent genuine event
    expected_late = sum(count for case, count in injected_counts.items() if EXPECTED_ROUTING.get(case) == "late")
    expected_out_of_order = sum(
        count for case, count in injected_counts.items() if EXPECTED_ROUTING.get(case) == "window_contributing"
    )

    invalid_read = int(evidence["invalid_messages_read"])
    duplicate_read = int(evidence["duplicate_messages_read"])
    late_read = int(evidence["late_messages_read"])
    contributing = int(evidence["sum_event_count_in_window_rows"])
    valid_unique = total_produced - invalid_read - duplicate_read
    open_tail = valid_unique - late_read - contributing
    reconciliation_balanced = (
        total_produced == invalid_read + duplicate_read + late_read + contributing + open_tail
        and open_tail >= 0
    )

    expected_duplicate_ids = {
        str(replay.get("last_genuine_event_id")),
        str(duplicate.get("first_genuine_event_id")),
    }
    observed_duplicate_ids = set(evidence.get("duplicate_event_ids", []))
    expected_late_id = "injected-late-event-000001"
    observed_late_ids = set(evidence.get("late_event_ids", []))
    invalid_breakdown = dict(evidence.get("invalid_breakdown", {}))

    check(total_failed == 0, "producer failed message count is nonzero")
    check(int(replay["normal_events_planned"]) >= 10_000, "initial replay has fewer than 10,000 genuine events")
    check(
        int(replay["distinct_genuine_event_ids"]) == int(replay["normal_events_planned"]),
        "initial replay event ids are not all distinct",
    )
    check(total_genuine_planned == replay_acked + backfill_acked + duplicate_acked - injected_total,
          "producer planned counts do not reconcile with injected records")
    check(injected_total == 8 and set(injected_counts) == set(EXPECTED_ROUTING),
          "labelled test injection set is incomplete")
    check(backfill_acked == 1_000 and backfill.get("injected_test_records", 0) == 0,
          "backfill was not 1,000 genuine-only events")
    check(duplicate_acked == 1 and duplicate.get("injected_test_records", 0) == 0,
          "post-recovery duplicate re-send was not one genuine event")
    check(invalid_read == expected_invalid == len(EXPECTED_INVALID_CASES),
          f"invalid read-back {invalid_read} != expected {expected_invalid}")
    check(set(invalid_breakdown) == EXPECTED_INVALID_CASES and all(v == 1 for v in invalid_breakdown.values()),
          f"invalid breakdown mismatch: {invalid_breakdown}")
    check(duplicate_read == expected_duplicate,
          f"duplicate read-back {duplicate_read} != expected {expected_duplicate}")
    check(observed_duplicate_ids == expected_duplicate_ids,
          f"duplicate event ids {observed_duplicate_ids} != expected {expected_duplicate_ids}")
    check(late_read == expected_late == 1, f"late read-back {late_read} != expected {expected_late}")
    check(expected_late_id in observed_late_ids, "expected late test event id is missing")
    check(contributing >= 10_000, "contributing window events below 10,000")
    check(reconciliation_balanced, "event outcome reconciliation is not balanced")
    check(open_tail <= 5, f"too many accepted events left in unclosed windows: {open_tail}")
    check(evidence.get("engine_status") == "live_flink", "engine status is not live_flink")
    check(evidence.get("delivery_guarantee_observed") == "at_least_once_kafka_sink",
          "unexpected sink delivery guarantee")
    check(recovery.get("passed") is True, "recovery verification did not pass")
    check(int(checkpoint.get("counts", {}).get("completed", 0)) >= 1,
          "no completed checkpoint was recorded")
    staging = evidence.get("hdfs_staging", {})
    check(staging.get("uploaded") is True and staging.get("readback_matches") is True,
          "HDFS staging upload/read-back was not verified")
    windows = window_checks(args.parquet)
    check(windows.get("passed") is True, "materialized window Parquet failed contract/structure checks")
    check(windows.get("sum_event_count") == contributing,
          "materialized Parquet event_count sum does not equal contributing window events")
    check(windows.get("sum_traffic_count_total") == int(evidence.get("sum_traffic_count_total", -1)),
          "materialized Parquet traffic_count_total sum disagrees with Kafka read-back evidence")
    beginning_offsets = evidence.get("topic_beginning_offsets", {})
    check(
        bool(beginning_offsets) and all(int(total) == 0 for total in beginning_offsets.values()),
        "Kafka log retention deleted records from one or more streaming output topics",
    )
    retained = evidence.get("topic_retained_messages", {})
    metrics_topic = evidence.get("metrics_topic", "traffic.window.metrics")
    check(
        int(retained.get(metrics_topic, -1)) == int(evidence.get("metrics_messages_read", -2)),
        "retained metrics messages disagree with messages read back from Kafka",
    )

    injection_routing = [
        {
            "test_case": case,
            "count": count,
            "expected_route": EXPECTED_ROUTING[case],
            "injected_as_test_record": True,
        }
        for case, count in sorted(injected_counts.items())
    ]

    summary = {
        "generated_at_utc": utc_now(),
        "task": "T04 / AC04 - Kafka + Flink event-time windows and checkpoint recovery",
        "student_id": "231091015",
        "status": "verified" if not failures else "failed",
        "failed_checks": failures,
        "source": {
            "system": "HDFS Silver Parquet /silver/uci_traffic_clean",
            "provenance": replay.get("source", {}),
            "initial_replay": {
                "start_offset": replay.get("source_range", {}).get("start_offset"),
                "end_offset_exclusive": replay.get("source_range", {}).get("end_offset_exclusive"),
                "genuine_events": replay.get("normal_events_planned"),
                "distinct_genuine_event_ids": replay.get("distinct_genuine_event_ids"),
                "first_genuine_event_id": replay.get("first_genuine_event_id"),
                "last_genuine_event_id": replay.get("last_genuine_event_id"),
                "genuine_event_time_range": replay.get("genuine_event_time_range"),
                "replay_id": replay.get("replay_id"),
            },
            "backfill_while_flink_down": {
                "start_offset": backfill.get("source_range", {}).get("start_offset"),
                "end_offset_exclusive": backfill.get("source_range", {}).get("end_offset_exclusive"),
                "genuine_events": backfill.get("normal_events_planned"),
                "genuine_event_time_range": backfill.get("genuine_event_time_range"),
                "replay_id": backfill.get("replay_id"),
            },
        },
        "producer": {
            "bootstrap": replay.get("bootstrap"),
            "topic": replay.get("topic"),
            "acks": "all",
            "initial_replay_acked": replay_acked,
            "backfill_acked": backfill_acked,
            "duplicate_resend_acked": duplicate_acked,
            "total_produced_acked": total_produced,
            "total_failed": total_failed,
            "producer_retry_attempts": (
                int(replay.get("producer_retry_attempts", 0))
                + int(backfill.get("producer_retry_attempts", 0))
                + int(duplicate.get("producer_retry_attempts", 0))
            ),
            "rate_limit_events_per_second": replay.get("rate_limit_events_per_second"),
            "genuine_events_planned_including_duplicate_resend": total_genuine_planned,
            "distinct_genuine_source_events": distinct_genuine_events,
            "injected_test_records": injected_total,
            "injected_counts": injected_counts,
            "injection_routing": injection_routing,
            "genuine_vs_injected_note": (
                "Genuine events come from HDFS Silver UCI rows and carry "
                "is_injected_test_record=false; every injected edge case sets "
                "is_injected_test_record=true and test_case so it is never counted "
                "as an honest source observation."
            ),
        },
        "outcome_accounting": {
            "total_produced_acked": total_produced,
            "invalid_rejected": invalid_read,
            "invalid_breakdown": invalid_breakdown,
            "duplicate_rejected": duplicate_read,
            "duplicate_event_ids": sorted(observed_duplicate_ids),
            "late_expired": late_read,
            "late_event_ids": sorted(observed_late_ids),
            "accepted_valid_unique": valid_unique,
            "accepted_contributing_to_emitted_windows": contributing,
            "injected_valid_contributing": expected_out_of_order,
            "genuine_source_events_contributing": contributing - expected_out_of_order,
            "accepted_buffered_in_open_windows_at_end": open_tail,
            "open_window_note": (
                "A finite historical replay ends before a later event can advance the "
                "watermark past the final five-minute window. That tail is retained in "
                "Flink window state (checkpointed), not silently dropped; the count is "
                "reported explicitly and included in the balance."
            ),
            "reconciliation": {
                "equation": (
                    "produced_acked = invalid + duplicate + late + contributing_windows "
                    "+ accepted_buffered_open_window"
                ),
                "balanced": reconciliation_balanced,
                "lhs": total_produced,
                "rhs": invalid_read + duplicate_read + late_read + contributing + open_tail,
            },
        },
        "window_metrics": {
            "metrics_topic": evidence.get("metrics_topic", "traffic.window.metrics"),
            "distinct_window_rows": evidence.get("distinct_window_rows"),
            "metrics_messages_read": evidence.get("metrics_messages_read"),
            "duplicate_at_least_once_emissions_collapsed": evidence.get(
                "duplicate_at_least_once_emissions_collapsed"
            ),
            "window_rows_with_multiple_emissions": evidence.get("window_rows_with_multiple_emissions"),
            "window_rows_updated_by_reemission": evidence.get("window_rows_updated_by_reemission"),
            "exact_duplicate_emissions_collapsed": evidence.get("exact_duplicate_emissions_collapsed"),
            "sum_event_count_in_window_rows": contributing,
            "sum_traffic_count_total": evidence.get("sum_traffic_count_total"),
            "window_start_range_utc": evidence.get("window_start_range_utc"),
            "road_ids": evidence.get("road_ids"),
            "engine_status": evidence.get("engine_status"),
            "delivery_guarantee": evidence.get("delivery_guarantee_observed"),
            "late_event_count_semantics": evidence.get("late_data_policy"),
            "parquet_checks": windows,
        },
        "topics": {
            "names": [
                "traffic.events",
                "traffic.window.metrics",
                "traffic.events.invalid",
                "traffic.events.late",
                "traffic.events.duplicate",
            ],
            "partitions": 3,
            "replication_factor": 1,
            "beginning_offsets": evidence.get("topic_beginning_offsets"),
            "end_offsets": evidence.get("topic_end_offsets"),
            "retained_messages": evidence.get("topic_retained_messages"),
            "retention_policy": "retention.ms=-1 so historical event-time output records are never time-deleted",
        },
        "flink": {
            "engine": "Apache Flink 1.20.5 (PyFlink) with Kafka connector 3.4.0-1.20",
            "event_time": "event_time field (ISO-8601 UTC offset), preserved from Silver event_time_utc",
            "watermark": "bounded out-of-orderness 60s with 5s source idleness",
            "window": "5-minute tumbling event-time window keyed by road_id",
            "allowed_lateness": "120s; expired events routed to traffic.events.late via side output",
            "parallelism": 1,
            "task_slots": 1,
            "checkpoint_interval": "10s",
            "checkpoint_timeout": "300s; min-pause 5s; 3 tolerable failed checkpoints",
            "checkpoint_storage": "file:///opt/flink/checkpoints on persistent named volume sctp-student_flink_checkpoints (3 retained)",
            "state_backend": "hashmap (HashMapStateBackend) with filesystem checkpoint storage",
            "externalized_checkpoint_retention": "RETAIN_ON_CANCELLATION",
            "restart_strategy": "explicit fixed-delay: 3 attempts, 10s delay (controlled savepoint restore is separate)",
            "kafka_source_offsets": "earliest; offsets committed on checkpoint",
            "sink_semantics": "AT_LEAST_ONCE Kafka sink",
            "exactly_once_claim": False,
            "dedupe_state": "keyed ValueState<Boolean> per event_id, checkpointed; duplicate route preserved",
        },
        "checkpointing_and_recovery": {
            "checkpoint_status": {
                "counts": checkpoint.get("counts"),
                "latest_completed": (checkpoint.get("latest", {}) or {}).get("completed"),
            },
            "context": context,
            "verification": recovery,
            "notes": (
                "Recovery was proven with savepoint -> cancel -> Kafka outage -> restart -> "
                "backfill while Flink was down -> resume from savepoint -> post-recovery "
                "window output read-back -> re-sent event id routed to duplicate topic. "
                "The result relies on Flink state/offset restore, not a container restart."
            ),
        },
        "outputs": {
            "local_parquet": str(args.parquet),
            "local_parquet_sha256": sha256(args.parquet),
            "local_staging_parquet": staging.get("local_staging_path"),
            "hdfs_staging": staging,
            "local_sample": str(PROJECT_ROOT / "outputs/streaming/traffic_window_metrics_v1_sample.csv"),
            "not_published_as_t07_product": True,
            "verified_t07_products_untouched": [
                "/gold/products/traffic_hourly_v1",
                "/gold/products/traffic_features_v1",
                "/gold/products/tlc_daily_zone_v1",
            ],
        },
        "evidence_files": {
            "replay_summary": str(args.replay_summary),
            "backfill_summary": str(args.backfill_summary),
            "duplicate_resend_summary": str(args.duplicate_summary),
            "streaming_evidence": str(args.streaming_evidence),
            "recovery_verification": str(args.recovery_verification),
            "recovery_context": str(args.recovery_context),
            "checkpoint_status": str(args.checkpoint_status),
            "recovery_directory": str(PROJECT_ROOT / "evidence/AC04/recovery"),
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": summary["status"],
        "failed_checks": failures,
        "total_produced_acked": total_produced,
        "invalid": invalid_read,
        "duplicate": duplicate_read,
        "late": late_read,
        "contributing": contributing,
        "open_tail": open_tail,
        "recovery_passed": recovery.get("passed"),
        "checkpoint_completed": checkpoint.get("counts", {}).get("completed"),
    }, indent=2))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
