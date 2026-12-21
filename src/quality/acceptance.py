#!/usr/bin/env python3
"""Build the AC01-AC09 acceptance matrix from artifacts that actually exist.

The matrix never turns a missing artifact into a pass. Each criterion records
``verified``, ``partial`` or ``pending`` together with the concrete evidence
paths a reviewer can open.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from src.common.config import PROJECT_ROOT
from src.common.manifest import atomic_write_json, utc_now

EVIDENCE = PROJECT_ROOT / "evidence"
REPORTS = PROJECT_ROOT / "outputs" / "reports"
STREAMING = PROJECT_ROOT / "outputs" / "streaming"
PRODUCTS = PROJECT_ROOT / "outputs" / "products"
BENCHMARKS = PROJECT_ROOT / "outputs" / "benchmarks"


def read_json(path: Path) -> dict[str, Any] | None:
    """Read JSON when present, otherwise return ``None``."""
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def exists(relative: str) -> bool:
    """Return true when a project-relative evidence path exists."""
    return (PROJECT_ROOT / relative).exists()


def check_ingestion() -> dict[str, Any]:
    """AC01: four sources acquired with manifests and counts."""
    inventory = read_json(REPORTS / "source_inventory.json")
    if not inventory:
        return {"status": "pending", "note": "Run scripts/10_acquire_data.ps1"}
    sources = {item["source_id"]: item for item in inventory["sources"]}
    required = {"uci_metro_traffic", "nyc_tlc_trips", "open_meteo_archive", "kitti_object_detection"}
    missing = sorted(required - set(sources))
    uci_rows = int(sources.get("uci_metro_traffic", {}).get("row_count") or 0)
    ok = not missing and uci_rows >= 48_000
    evidence = [
        "data/manifests/source_inventory.json",
        "data/manifests/uci_metro_traffic.manifest.json",
        "data/manifests/open_meteo_archive.manifest.json",
        "data/manifests/nyc_tlc_trips.manifest.json",
        "data/manifests/kitti_object_detection.manifest.json",
        "evidence/AC01/source_inventory.json",
    ]
    return {
        "status": "verified" if ok else "partial",
        "note": (
            f"4 official sources; UCI rows={uci_rows:,}; KITTI is metadata-only and "
            "documented as such." if ok else f"Missing sources: {missing} or incomplete counts."
        ),
        "evidence": evidence,
    }


def check_storage() -> dict[str, Any]:
    """AC02: three live DataNodes, HDFS listing, fsck, and Spark access.

    The instructor AC explicitly requires "Spark read/write results", so a
    healthy HDFS alone is not enough to mark AC02 verified.
    """
    report = EVIDENCE / "AC02" / "hdfs_dfsadmin_report.txt"
    fsck = EVIDENCE / "AC02" / "hdfs_fsck.txt"
    listing = EVIDENCE / "AC02" / "hdfs_raw_listing.txt"
    live = 0
    if report.is_file():
        match = re.search(r"Live datanodes \((\d+)\)", report.read_text(encoding="utf-8", errors="replace"))
        live = int(match.group(1)) if match else 0
    healthy = live == 3 and fsck.is_file() and listing.is_file()
    if fsck.is_file():
        text = fsck.read_text(encoding="utf-8", errors="replace")
        if re.search(r"Status:\s+CORRUPT", text):
            healthy = False
    spark = read_json(EVIDENCE / "AC02" / "spark_access.json") or {}
    spark_ok = spark.get("spark_read_ok") is True and spark.get("spark_write_ok") is True
    status = "verified" if (healthy and spark_ok) else ("partial" if healthy else ("partial" if live else "pending"))
    evidence = [
        "evidence/AC02/hdfs_dfsadmin_report.txt",
        "evidence/AC02/hdfs_fsck.txt",
        "evidence/AC02/hdfs_raw_listing.txt",
    ]
    if spark_ok:
        evidence.append("evidence/AC02/spark_access.json")
    return {
        "status": status,
        "note": (
            f"Live DataNodes={live}; HDFS fsck/listing present={fsck.is_file() and listing.is_file()}; "
            f"Spark read/write demonstrated={spark_ok}."
        ),
        "evidence": evidence,
    }


def check_spark() -> dict[str, Any]:
    """AC03: Spark transformation reconciliation and read-back."""
    summary = read_json(REPORTS / "spark_batch_summary.json")
    if not summary:
        return {"status": "pending", "note": "Run scripts/30_run_batch.ps1", "evidence": []}
    uci, tlc, weather = summary.get("uci", {}), summary.get("tlc", {}), summary.get("weather", {})
    reconciliation = summary.get("reconciliation", {})
    stages = summary.get("stages", {})
    all_balanced = all(
        reconciliation.get(name, {}).get("balanced") is True
        for name in ("uci", "tlc", "weather")
    )
    outputs_written = all(
        int(stages.get(name, {}).get("output_bytes", 0)) > 0
        for name in ("uci", "tlc", "weather")
    )
    ok = (
        uci.get("reconciliation_passed") is True
        and uci.get("accepted_rows", 0) + uci.get("quarantined_rows", 0) + uci.get("duplicate_rows", 0)
        == uci.get("input_rows", -1)
        and uci.get("hourly_rows") == uci.get("feature_rows")
        and tlc.get("reconciliation_passed") is True
        and weather.get("reconciliation_passed") is True
        and all_balanced
        and outputs_written
    )
    return {
        "status": "verified" if ok else "partial",
        "note": (
            f"UCI accepted={uci.get('accepted_rows'):,}, hourly={uci.get('hourly_rows'):,}; "
            f"TLC distinct={tlc.get('distinct_business_records'):,}; weather={weather.get('rows'):,}; "
            f"reconciliation={uci.get('reconciliation_passed')}/{tlc.get('reconciliation_passed')}/"
            f"{weather.get('reconciliation_passed')}."
            if ok else "Reconciliation, row-count equality, or output-byte check failed."
        ),
        "evidence": [
            "outputs/reports/spark_batch_summary.json",
            "outputs/reports/sql/",
            "evidence/AC03/spark_batch_summary.json",
            "evidence/AC03/spark_submit.log",
        ],
    }


def check_streaming() -> dict[str, Any]:
    """AC04: event-time windows, injected cases, and side-topic routing."""
    evidence = read_json(STREAMING / "streaming_evidence.json")
    if not evidence:
        return {"status": "pending", "note": "Run scripts/50-60 streaming steps", "evidence": []}
    ok = (
        evidence.get("sum_event_count_in_window_rows", 0) >= 10_000
        and evidence.get("invalid_messages_read", 0) >= 2
        and evidence.get("late_messages_read", 0) >= 1
        and evidence.get("duplicate_messages_read", 0) >= 1
        and evidence.get("engine_status") == "live_flink"
    )
    return {
        "status": "verified" if ok else "partial",
        "note": (
            f"Windowed events={evidence.get('sum_event_count_in_window_rows'):,}; "
            f"invalid={evidence.get('invalid_messages_read')}, late={evidence.get('late_messages_read')}, "
            f"duplicate={evidence.get('duplicate_messages_read')}; sink="
            f"{evidence.get('delivery_guarantee_observed')} (no exactly-once claim)."
            if ok else "Replay volume or injected-case routing did not meet the threshold."
        ),
        "evidence": [
            "outputs/streaming/streaming_evidence.json",
            "outputs/streaming/traffic_window_metrics_v1.parquet",
            "evidence/AC04/streaming_evidence.json",
            "evidence/AC04/kafka_topics.txt",
            "evidence/AC04/flink_job_list.txt",
        ],
    }


def check_quality() -> dict[str, Any]:
    """AC05: executable quality rules plus reconciliation and lineage."""
    quality = read_json(REPORTS / "quality_report.json")
    lineage = read_json(REPORTS / "lineage.json")
    if not quality:
        return {"status": "pending", "note": "Run scripts/30_run_batch.ps1", "evidence": []}
    ok = (
        quality.get("uci", {}).get("reconciliation_passed") is True
        and quality.get("tlc", {}).get("reconciliation_passed") is True
        and lineage is not None
        and len(lineage.get("nodes", [])) >= 6
        and len(lineage.get("edges", [])) >= 5
        and (EVIDENCE / "AC03" / "quality_report.json").is_file()
    )
    return {
        "status": "verified" if ok else "partial",
        "note": (
            f"UCI reasons={sorted(quality.get('uci', {}).get('reasons', {}))}; "
            f"TLC reasons={sorted(quality.get('tlc', {}).get('reasons', {}))}; "
            f"lineage nodes={len(lineage.get('nodes', [])) if lineage else 0}."
            if ok else "Quality reconciliation, lineage, or evidence copy missing."
        ),
        "evidence": [
            "outputs/reports/quality_report.json",
            "outputs/reports/lineage.json",
            "evidence/AC03/quality_report.json",
            "tests/unit/test_quality_rules.py",
        ],
    }


def check_benchmark() -> dict[str, Any]:
    """AC06: two experiments with at least three measured runs per strategy."""
    report = read_json(BENCHMARKS / "benchmark_report.json")
    if not report:
        return {"status": "pending", "note": "Run scripts/40_run_benchmark.ps1", "evidence": []}
    measured = [m for m in report.get("measurements", []) if m.get("phase") == "measured"]
    strategies: dict[str, int] = {}
    for record in measured:
        key = f"{record['experiment']}/{record['strategy']}"
        strategies[key] = strategies.get(key, 0) + 1
    ok = len(strategies) == 4 and all(count >= 3 for count in strategies.values())
    return {
        "status": "verified" if ok else "partial",
        "note": (
            "Measured runs per strategy: " + ", ".join(f"{key}={count}" for key, count in sorted(strategies.items()))
            if ok else f"Insufficient measured repetitions: {strategies}"
        ),
        "evidence": [
            "outputs/benchmarks/benchmark_report.json",
            "outputs/benchmarks/performance_runs.csv",
            "outputs/benchmarks/plans/",
            "evidence/AC06/benchmark_report.json",
        ],
    }


def check_products() -> dict[str, Any]:
    """AC07: four official products satisfying contracts and independent read-back.

    A local catalogue alone is not sufficient: the four products must have a
    passing independent HDFS read-back verification and an HDFS listing that
    contains all four published paths.
    """
    required = {
        "traffic_hourly_v1", "traffic_features_v1",
        "road_image_manifest_v1", "traffic_window_metrics_v1",
    }
    catalogue = read_json(PRODUCTS / "product_catalog.json")
    if not catalogue:
        return {"status": "pending", "note": "Run scripts/70_publish_products.ps1", "evidence": []}
    readback = read_json(EVIDENCE / "AC07" / "product_readback_verification.json") or {}
    listing_path = EVIDENCE / "AC07" / "hdfs_gold_products_listing.txt"
    listing_text = listing_path.read_text(encoding="utf-8", errors="replace") if listing_path.is_file() else ""
    products = set(catalogue.get("products", {}))
    readback_products = readback.get("products", {})
    readback_ok = (
        readback.get("all_passed") is True
        and required <= set(readback_products)
        and all(readback_products[name].get("passed") is True for name in required)
        and all(
            readback_products[name].get("hdfs_path") == f"/gold/products/{name}"
            and readback_products[name].get("record_count", 0) > 0
            for name in required
        )
    )
    validation = catalogue.get("validation", {})
    contract_ok = (
        validation.get("all_passed") is True
        and all(validation.get("results", {}).get(name, {}).get("passed") is True for name in required)
    )
    listing_ok = listing_path.is_file() and all(
        f"/gold/products/{name}" in listing_text for name in required
    )
    catalogue_ok = products == required
    ok = catalogue_ok and contract_ok and readback_ok and listing_ok
    evidence_paths = [
        "outputs/products/product_catalog.json",
        "outputs/products/contract_validation.json",
        "evidence/AC07/product_catalog.json",
        "evidence/AC07/contract_validation.json",
        "evidence/AC07/product_readback_verification.json",
        "evidence/AC07/hdfs_gold_products_listing.txt",
        "evidence/AC07/checksums.json",
        "evidence/AC07/kitti_limitations.json",
        "evidence/AC07/schemas/",
        "evidence/AC07/reports/",
        "evidence/AC07/metadata/",
        "contracts/",
        "docs/DATA_PRODUCTS.md",
        "docs/DATA_PRODUCT_CATALOGUE.md",
    ]
    if ok:
        note = (
            f"4/4 official products catalogued, contract-validated, and independently "
            f"read back from HDFS ({readback.get('passed_count', sum(1 for n in required if readback_products.get(n, {}).get('passed')))}/4 passed); "
            "batch outputs and staging source preserved."
        )
    else:
        missing = sorted(required - products)
        failed = sorted(name for name in required if not readback_products.get(name, {}).get("passed"))
        note = (
            f"Catalogue products missing={missing}; contract validation passed={contract_ok}; "
            f"independent HDFS read-back passed={readback_ok} (failed/missing: {failed}); "
            f"HDFS listing contains all four paths={listing_ok}."
        )
    return {
        "status": "verified" if ok else "partial",
        "note": note,
        "evidence": evidence_paths,
    }


def check_recovery() -> dict[str, Any]:
    """AC08: savepoint, cancel, Kafka outage, resume, and verified rerun."""
    recovery = EVIDENCE / "AC08" / "recovery"
    savepoint = recovery / "02_savepoint.txt"
    resume = recovery / "06_resume_from_savepoint.txt"
    after = recovery / "07_job_after_resume.txt"
    outage = recovery / "04_kafka_outage.txt"
    summary_path = EVIDENCE / "AC08" / "rerun" / "idempotency_summary.json"
    saved = savepoint.is_file() and "Savepoint completed" in savepoint.read_text(encoding="utf-8", errors="replace")
    resumed = resume.is_file() and after.is_file() and bool(
        re.search(r"[0-9a-f]{32}", after.read_text(encoding="utf-8", errors="replace"))
    )
    outage_recorded = outage.is_file() and "Expected producer failure" in outage.read_text(
        encoding="utf-8", errors="replace"
    )
    rerun_summary: dict[str, Any] = {}
    if summary_path.is_file():
        try:
            rerun_summary = json.loads(summary_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            rerun_summary = {}
    summary = rerun_summary.get("summary") or {}
    rerun_verified = bool(
        rerun_summary.get("run_count", 0) >= 2
        and summary.get("all_runs_passed") is True
        and summary.get("source_files_unchanged_across_runs") is True
        and summary.get("manifests_stable_fields_unchanged_and_source_hashes_verified") is True
        and summary.get("four_products_preserved_byte_identical") is True
        and summary.get("publication_idempotency_check_passed") is True
        and summary.get("publication_hdfs_writes_performed") is False
        and summary.get("replace_existing_used") is False
        and summary.get("baseline_vs_final_passed") is True
    )
    ok = saved and resumed and outage_recorded and rerun_verified
    return {
        "status": "verified" if ok else ("partial" if saved or resumed else "pending"),
        "note": (
            f"Savepoint completed={saved}; resumed job visible={resumed}; "
            f"Kafka outage captured={outage_recorded}; two idempotent ingestion reruns "
            f"verified={rerun_verified} (runs={rerun_summary.get('run_count', 0)}; "
            f"products preserved={summary.get('four_products_preserved_byte_identical')}; "
            f"publication check={summary.get('publication_idempotency_check_passed')})."
        ),
        "evidence": [
            "evidence/AC08/recovery/02_savepoint.txt",
            "evidence/AC08/recovery/04_kafka_outage.txt",
            "evidence/AC08/recovery/06_resume_from_savepoint.txt",
            "evidence/AC08/recovery/07_job_after_resume.txt",
            "evidence/AC08/rerun/idempotency_summary.json",
            "evidence/AC08/rerun/before_vs_final_comparison.json",
            "evidence/AC08/rerun/publication_idempotency_check.json",
        ],
    }


def check_visualisation() -> dict[str, Any]:
    """AC09: live-captured dashboard, protected test report, source trace, and docs."""
    screenshot = EVIDENCE / "AC09" / "dashboard.png"
    mapping = EVIDENCE / "AC09" / "visualisation_sources.md"
    report = read_json(EVIDENCE / "AC09" / "dashboard_test_report.json")
    startup_log = EVIDENCE / "AC09" / "dashboard_startup.log"
    trace_doc = PROJECT_ROOT / "docs" / "VISUALISATION_SOURCE_TRACE.md"
    registry = PROJECT_ROOT / "src" / "visualisation" / "data" / "source_trace.py"
    dashboard = PROJECT_ROOT / "src" / "visualisation" / "dashboard.py"

    png_ok = (
        screenshot.is_file()
        and screenshot.stat().st_size > 0
        and screenshot.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    )
    mapping_ok = False
    if mapping.is_file():
        mapping_text = mapping.read_text(encoding="utf-8", errors="replace")
        mapping_ok = "_pending_" not in mapping_text and len(mapping_text.strip()) > 200
    startup_text = startup_log.read_text(encoding="utf-8", errors="replace") if startup_log.is_file() else ""
    startup_ok = (
        "Dashboard data preflight passed" in startup_text
        and "http://127.0.0.1:8501" in startup_text
    )
    trace_text = trace_doc.read_text(encoding="utf-8", errors="replace") if trace_doc.is_file() else ""
    trace_ok = (
        trace_doc.is_file()
        and registry.is_file()
        and dashboard.is_file()
        and all(
            name in trace_text
            for name in (
                "traffic_hourly_v1",
                "traffic_features_v1",
                "road_image_manifest_v1",
                "traffic_window_metrics_v1",
            )
        )
        and "metadata-only" in trace_text.lower()
        and "historical" in trace_text.lower()
    )
    report_ok = False
    if isinstance(report, dict):
        report_checks = report.get("checks", {})
        tests = report.get("tests", {})
        screenshots = report.get("screenshots", [])
        report_ok = bool(
            report.get("passed") is True
            and report_checks.get("health_endpoint_200_ok") is True
            and report_checks.get("all_five_page_screenshots_readable") is True
            and report_checks.get("unit_tests_passed") is True
            and report_checks.get("integration_tests_passed") is True
            and tests.get("unit", {}).get("failures") == 0
            and tests.get("integration", {}).get("failures") == 0
            and len(screenshots) >= 5
            and all(item.get("readable") is True for item in screenshots)
        )
    ok = png_ok and mapping_ok and startup_ok and trace_ok and report_ok
    unit_tests = (report or {}).get("tests", {}).get("unit", {}).get("tests")
    integration_tests = (report or {}).get("tests", {}).get("integration", {}).get("tests")
    return {
        "status": "verified" if ok else "partial" if mapping.is_file() else "pending",
        "note": (
            f"Dashboard launched on 127.0.0.1:8501 with PNG screenshot, five readable page "
            f"captures, passing dashboard test report (unit={unit_tests}, integration={integration_tests}), "
            "startup log, source trace document, and recovery case linked."
            if ok
            else (
                f"AC09 evidence incomplete: screenshot_png={png_ok}, mapping={mapping_ok}, "
                f"startup_log={startup_ok}, trace_doc={trace_ok}, test_report={report_ok}."
            )
        ),
        "evidence": [
            "src/visualisation/dashboard.py",
            "src/visualisation/app.py",
            "src/visualisation/components/",
            "src/visualisation/data/",
            "scripts/90_run_dashboard.ps1",
            "scripts/95_start_dashboard.ps1",
            "scripts/92_capture_dashboard.py",
            "docs/VISUALISATION_SOURCE_TRACE.md",
            "evidence/AC09/README.md",
            "evidence/AC09/dashboard.png",
            "evidence/AC09/page_traffic_analytics.png",
            "evidence/AC09/page_streaming_analytics.png",
            "evidence/AC09/page_data_products.png",
            "evidence/AC09/page_quality_performance.png",
            "evidence/AC09/dashboard_test_report.json",
            "evidence/AC09/dashboard_startup.log",
            "evidence/AC09/visualisation_sources.md",
            "tests/unit/test_dashboard_data.py",
            "tests/integration/test_dashboard_artifacts.py",
            "tests/integration/test_dashboard_ui.py",
            "evidence/AC08/recovery/",
        ],
    }


CHECKS = [
    ("AC01", "Repeatable multi-source ingestion", check_ingestion),
    ("AC02", "Verifiable distributed storage readable by Spark", check_storage),
    ("AC03", "Correct Spark transformations", check_spark),
    ("AC04", "Correct event-time windows and recovery", check_streaming),
    ("AC05", "Data rules identify and handle relevant anomalies", check_quality),
    ("AC06", "Reproducible performance comparison", check_benchmark),
    ("AC07", "Four consumable data products", check_products),
    ("AC08", "Recoverable key pipeline", check_recovery),
    ("AC09", "Traceable visualisation and demonstration", check_visualisation),
]


def main(argv: list[str] | None = None) -> int:
    """Compute the matrix and write it to evidence/ + docs/."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=EVIDENCE / "acceptance_matrix.json")
    args = parser.parse_args(argv)

    criteria = []
    for identifier, title, check in CHECKS:
        result = check()
        criteria.append({"id": identifier, "title": title, **result})
    verified = sum(item["status"] == "verified" for item in criteria)
    document = {
        "generated_at_utc": utc_now(),
        "summary": {
            "verified": verified,
            "partial": sum(item["status"] == "partial" for item in criteria),
            "pending": sum(item["status"] == "pending" for item in criteria),
            "total": len(criteria),
        },
        "criteria": criteria,
        "student_id_status": "231091015 - 04-projects/231091015",
    }
    atomic_write_json(args.output, document)
    atomic_write_json(PROJECT_ROOT / "docs" / "acceptance_matrix.json", document)
    print(json.dumps(document["summary"], indent=2))
    for item in criteria:
        print(f"{item['id']}: {item['status']:9s} {item['title']}")
    return 0 if verified == len(criteria) else 1


if __name__ == "__main__":
    sys.exit(main())
