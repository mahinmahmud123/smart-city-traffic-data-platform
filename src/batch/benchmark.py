#!/usr/bin/env python3
"""Controlled Spark performance experiments (T06).

Experiment A compares CSV with Parquet using identical rows, columns, and query
logic. Experiment B compares unpartitioned with date-partitioned Parquet for a
selective date predicate. Each strategy gets one discarded warm-up and three
measured runs. All inputs and outputs live in HDFS so driver and executor see the
same bytes.
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import (
    DateType,
    DoubleType,
    IntegerType,
    StructField,
    StructType,
    TimestampType,
)

TLC_COLUMNS = (
    "tpep_pickup_datetime",
    "tpep_dropoff_datetime",
    "PULocationID",
    "DOLocationID",
    "passenger_count",
    "trip_distance",
    "fare_amount",
    "total_amount",
    "payment_type",
)
TLC_SCHEMA = StructType(
    [
        StructField("tpep_pickup_datetime", TimestampType(), True),
        StructField("tpep_dropoff_datetime", TimestampType(), True),
        StructField("PULocationID", IntegerType(), True),
        StructField("DOLocationID", IntegerType(), True),
        StructField("passenger_count", IntegerType(), True),
        StructField("trip_distance", DoubleType(), True),
        StructField("fare_amount", DoubleType(), True),
        StructField("total_amount", DoubleType(), True),
        StructField("payment_type", IntegerType(), True),
        StructField("pickup_date", DateType(), True),
    ]
)


def utc_now() -> str:
    """Return an ISO-8601 UTC timestamp."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def hdfs_size(spark: SparkSession, uri: str) -> tuple[int, int]:
    """Return (bytes, files) for an HDFS path through the Hadoop FS API."""
    jvm = spark._jvm  # type: ignore[attr-defined]
    hadoop_conf = spark._jsc.hadoopConfiguration()  # type: ignore[attr-defined]
    path = jvm.org.apache.hadoop.fs.Path(uri)
    filesystem = path.getFileSystem(hadoop_conf)
    summary = filesystem.getContentSummary(path)
    return int(summary.getLength()), int(summary.getFileCount())


def timed_collect(frame: DataFrame) -> tuple[float, list]:
    """Execute an action and return elapsed seconds plus collected rows."""
    started = time.perf_counter()
    rows = frame.collect()
    return round(time.perf_counter() - started, 3), rows


def run(args: argparse.Namespace) -> dict[str, Any]:
    """Materialize controlled datasets, measure both experiments, and save evidence."""
    spark = (
        SparkSession.builder.appName(args.app_name)
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", str(args.shuffle_partitions))
        .config("spark.sql.adaptive.enabled", "true")
        .config("spark.sql.adaptive.coalescePartitions.enabled", "true")
        .config("spark.sql.parquet.compression.codec", "snappy")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    reports = Path(args.report_dir)
    plans = reports / "plans"
    plans.mkdir(parents=True, exist_ok=True)

    try:
        source = spark.read.parquet(args.tlc_parquet).select(*TLC_COLUMNS)
        subset = source.where(
            (F.to_date("tpep_pickup_datetime") >= F.lit(args.start_date))
            & (F.to_date("tpep_pickup_datetime") < F.lit(args.end_date))
        ).withColumn("pickup_date", F.to_date("tpep_pickup_datetime"))
        subset_count = subset.count()
        if subset_count == 0:
            raise ValueError("The benchmark subset is empty; check the date range")

        bench_base = f"{args.bench_uri.rstrip('/')}/{args.run_id}"
        csv_uri = f"{bench_base}/tlc_csv"
        parquet_uri = f"{bench_base}/tlc_parquet_unpartitioned"
        partitioned_uri = f"{bench_base}/tlc_parquet_by_date"

        subset.repartition(4).write.mode("overwrite").option("header", True).csv(csv_uri)
        subset.repartition(4).write.mode("overwrite").parquet(parquet_uri)
        subset.repartition(4).write.mode("overwrite").partitionBy("pickup_date").parquet(
            partitioned_uri
        )

        from_csv = (
            spark.read.option("header", True).schema(TLC_SCHEMA).csv(csv_uri).cache()
        )
        from_parquet = spark.read.parquet(parquet_uri).cache()
        if from_csv.count() != from_parquet.count() or from_parquet.count() != subset_count:
            raise AssertionError("CSV and Parquet benchmark inputs are not row-equivalent")
        from_csv.unpersist()
        from_parquet.unpersist()
        spark.catalog.clearCache()

        csv_bytes, csv_files = hdfs_size(spark, csv_uri)
        parquet_bytes, parquet_files = hdfs_size(spark, parquet_uri)
        partitioned_bytes, partitioned_files = hdfs_size(spark, partitioned_uri)

        aggregate_sql = """
            SELECT PULocationID AS pickup_location_id,
                   COUNT(*) AS trips,
                   ROUND(AVG(trip_distance), 3) AS avg_distance_miles
            FROM benchmark_trips
            GROUP BY PULocationID
            ORDER BY trips DESC
        """
        selective_sql = """
            SELECT PULocationID AS pickup_location_id,
                   COUNT(*) AS trips,
                   ROUND(AVG(trip_distance), 3) AS avg_distance_miles
            FROM benchmark_trips
            WHERE pickup_date = DATE '2024-01-02'
            GROUP BY PULocationID
            ORDER BY trips DESC
        """

        records: list[dict[str, Any]] = []
        experiment_plans: dict[str, str] = {}

        def measure(experiment: str, strategy: str, frame: DataFrame, input_bytes: int,
                    input_files: int, plan_name: str) -> None:
            # A warm-up run is recorded separately and excluded from the statistics.
            warm_seconds, warm_rows = timed_collect(frame)
            records.append({
                "run_id": args.run_id, "experiment": experiment, "strategy": strategy,
                "repetition": 0, "phase": "warmup", "dataset_rows": subset_count,
                "input_bytes": input_bytes, "input_files": input_files,
                "output_rows": len(warm_rows), "elapsed_seconds": warm_seconds,
                "cache_state": "uncached", "notes": "warm-up; excluded from statistics",
                "plan_path": f"plans/{plan_name}.txt",
            })
            plan_path = plans / f"{plan_name}.txt"
            plan_path.write_text(frame._jdf.queryExecution().toString(), encoding="utf-8")
            experiment_plans[plan_name] = str(plan_path)
            for repetition in range(1, args.repetitions + 1):
                # Avoid cached DataFrames and result reuse between measurements.
                frame.unpersist()
                elapsed, rows = timed_collect(frame)
                records.append({
                    "run_id": args.run_id, "experiment": experiment, "strategy": strategy,
                    "repetition": repetition, "phase": "measured", "dataset_rows": subset_count,
                    "input_bytes": input_bytes, "input_files": input_files,
                    "output_rows": len(rows), "elapsed_seconds": elapsed,
                    "cache_state": "uncached", "plan_path": f"plans/{plan_name}.txt",
                    "notes": "cold DataFrame cache; OS/HDFS page cache not explicitly cleared",
                })

        # Experiment A: CSV vs Parquet, full-column aggregation.
        spark.read.option("header", True).schema(TLC_SCHEMA).csv(csv_uri).createOrReplaceTempView(
            "benchmark_trips"
        )
        measure("A_csv_vs_parquet", "csv", spark.sql(aggregate_sql), csv_bytes, csv_files,
                "A_csv_full_aggregation")
        spark.read.parquet(parquet_uri).createOrReplaceTempView("benchmark_trips")
        measure("A_csv_vs_parquet", "parquet", spark.sql(aggregate_sql), parquet_bytes,
                parquet_files, "A_parquet_full_aggregation")

        # Experiment B: unpartitioned vs date-partitioned Parquet with a date filter.
        measure("B_partitioned_vs_unpartitioned", "unpartitioned_parquet",
                spark.sql(selective_sql), parquet_bytes, parquet_files,
                "B_unpartitioned_date_filter")
        spark.read.parquet(partitioned_uri).createOrReplaceTempView("benchmark_trips")
        measure("B_partitioned_vs_unpartitioned", "partitioned_parquet",
                spark.sql(selective_sql), partitioned_bytes, partitioned_files,
                "B_partitioned_date_filter")

        import csv as csv_module

        runs_path = reports / "performance_runs.csv"
        with runs_path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv_module.DictWriter(stream, fieldnames=list(records[0].keys()))
            writer.writeheader()
            writer.writerows(records)

        measured = [record for record in records if record["phase"] == "measured"]
        statistics: dict[str, Any] = {}
        for experiment in {record["experiment"] for record in measured}:
            for strategy in {record["strategy"] for record in measured if record["experiment"] == experiment}:
                values = [
                    record["elapsed_seconds"] for record in measured
                    if record["experiment"] == experiment and record["strategy"] == strategy
                ]
                statistics[f"{experiment}/{strategy}"] = {
                    "runs": values,
                    "median_seconds": round(sorted(values)[len(values) // 2], 3),
                    "min_seconds": min(values),
                    "max_seconds": max(values),
                }

        report = {
            "run_id": args.run_id,
            "generated_at_utc": utc_now(),
            "dataset": {
                "source": "nyc_tlc_trips",
                "source_month": "2024-01",
                "subset_start_date": args.start_date,
                "subset_end_date_exclusive": args.end_date,
                "rows": subset_count,
                "columns": list(TLC_COLUMNS),
            },
            "environment": {
                "spark_version": spark.version,
                "spark_master": spark.sparkContext.master,
                "application_id": spark.sparkContext.applicationId,
                "shuffle_partitions": args.shuffle_partitions,
                "executor_instances": spark.sparkContext.getConf().get(
                    "spark.executor.instances", "standalone-default"
                ),
            },
            "inputs": {
                "csv_bytes": csv_bytes, "csv_files": csv_files,
                "parquet_bytes": parquet_bytes, "parquet_files": parquet_files,
                "partitioned_parquet_bytes": partitioned_bytes,
                "partitioned_parquet_files": partitioned_files,
            },
            "method": {
                "warmup": "one warm-up execution per strategy, excluded from statistics",
                "cache": "Spark DataFrame cache cleared; HDFS/OS page cache not explicitly dropped",
                "query_logic_held_constant": True,
                "source_range_held_constant": True,
                "repetitions": args.repetitions,
            },
            "statistics": statistics,
            "plans": experiment_plans,
            "measurements": records,
        }
        (reports / "benchmark_report.json").write_text(
            json.dumps(report, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8"
        )
        return report
    finally:
        spark.stop()


def main() -> None:
    """Parse CLI options and execute the benchmark."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tlc-parquet", required=True)
    parser.add_argument("--bench-uri", required=True)
    parser.add_argument("--report-dir", required=True)
    parser.add_argument("--start-date", default="2024-01-01")
    parser.add_argument("--end-date", default="2024-01-04")
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--shuffle-partitions", type=int, default=8)
    parser.add_argument("--app-name", default="sctp-benchmark")
    parser.add_argument("--run-id", default=datetime.now(timezone.utc).strftime("bench-%Y%m%dT%H%M%SZ"))
    args = parser.parse_args()
    result = run(args)
    print(json.dumps({"run_id": result["run_id"], "statistics": result["statistics"]}, indent=2))
    if result["dataset"]["rows"] == 0:  # pragma: no cover - defensive guard
        raise SystemExit("Empty benchmark dataset")


if __name__ == "__main__":
    main()
