#!/usr/bin/env python3
"""Independent read-back verification of HDFS Parquet outputs from the full batch run."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from pyspark.sql import SparkSession

CHECKS = [
    ("silver.uci_traffic_clean", "/silver/uci_traffic_clean", 40565),
    ("silver.weather_hourly_clean", "/silver/weather_hourly_clean", 52560),
    ("silver.tlc_trips_clean", "/silver/tlc_trips_clean", 2926120),
    ("gold.traffic_hourly_v1", "/gold/products/traffic_hourly_v1", 40565),
    ("gold.traffic_features_v1", "/gold/products/traffic_features_v1", 40565),
    ("gold.tlc_daily_zone_v1", "/gold/products/tlc_daily_zone_v1", 6947),
    ("quality.uci_quarantined", "/gold/quality/uci_quarantined", 10),
    ("quality.uci_duplicates", "/gold/quality/uci_duplicates", 7629),
    ("quality.tlc_quarantined_sample", "/gold/quality/tlc_quarantined_sample", 5000),
    ("analytics.q1_hourly_volume_profile", "/gold/analytics/q1_hourly_volume_profile", 24),
    ("analytics.q2_weekday_weekend", "/gold/analytics/q2_weekday_weekend", 2),
    ("analytics.q3_monthly_traffic_distribution", "/gold/analytics/q3_monthly_traffic_distribution", 64),
    ("analytics.q4_tlc_daily_trips", "/gold/analytics/q4_tlc_daily_trips", 31),
    ("analytics.q5_tlc_weekday_weekend", "/gold/analytics/q5_tlc_weekday_weekend", 2),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    spark = (
        SparkSession.builder.appName("sctp-batch-output-verification")
        .config("spark.sql.shuffle.partitions", "4")
        .getOrCreate()
    )
    results = []
    try:
        for name, path, expected in CHECKS:
            try:
                frame = spark.read.parquet(path)
                rows = frame.count()
                entry = {
                    "name": name,
                    "path": path,
                    "rows": rows,
                    "expected_rows": expected,
                    "columns": frame.columns,
                    "readable": True,
                    "passed": rows == expected,
                }
            except Exception as exc:  # noqa: BLE001 - record the exact read failure
                entry = {
                    "name": name,
                    "path": path,
                    "rows": None,
                    "expected_rows": expected,
                    "columns": [],
                    "readable": False,
                    "passed": False,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            results.append(entry)
            print(json.dumps(entry, sort_keys=True), flush=True)
    finally:
        spark.stop()

    document = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "spark_version": spark.version,
        "all_passed": all(item["passed"] for item in results),
        "checks": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0 if document["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
