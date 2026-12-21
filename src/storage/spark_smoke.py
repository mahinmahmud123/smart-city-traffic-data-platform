"""AC02 storage proof: Spark reads the HDFS smoke fixture and writes Parquet.

The instructor specification for T02/AC02 requires storage evidence *and*
"Spark read/write results". This job runs inside the ``sctp/spark`` image on the
Compose network, reads the tiny text fixture from ``/raw``, writes a one-row
Parquet object to ``/silver``, reads it back, and records the result as
``evidence/AC02/spark_access.json``. It never touches the source datasets and
does not start the batch profile.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from pyspark.sql import SparkSession

EXPECTED_INPUT_LINES = 3


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        default="hdfs://namenode:9000/raw/smoke/hello_sctp.txt",
        help="HDFS path of the text fixture.",
    )
    parser.add_argument(
        "--output",
        default="hdfs://namenode:9000/silver/_smoke/hello_parquet",
        help="HDFS directory for the Parquet round-trip.",
    )
    parser.add_argument(
        "--evidence",
        default="evidence/AC02/spark_access.json",
        help="Local JSON file with the verification result.",
    )
    return parser.parse_args()


def aggregate_text(lines) -> str:
    """Join the fixture rows exactly the way Spark reads them."""
    return "\n".join(row.value for row in lines)


def main() -> None:
    args = parse_args()

    spark = (
        SparkSession.builder.appName("sctp-ac02-storage-smoke")
        .config("spark.hadoop.fs.defaultFS", "hdfs://namenode:9000")
        .config("spark.sql.shuffle.partitions", "2")
        .config("spark.sql.parquet.compression.codec", "snappy")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    # Remove a previous round-trip directory without relying on shell commands.
    hadoop_conf = spark.sparkContext._jsc.hadoopConfiguration()
    jvm = spark.sparkContext._jvm
    fs = jvm.org.apache.hadoop.fs.FileSystem.get(hadoop_conf)
    output_path = jvm.org.apache.hadoop.fs.Path(args.output)
    if fs.exists(output_path):
        fs.delete(output_path, True)

    text = spark.read.text(args.input)
    input_count = text.count()
    input_payload = aggregate_text(text.collect())

    frame = spark.createDataFrame([(1, input_payload)], "id int, payload string")
    frame.write.mode("overwrite").parquet(args.output)

    readback = spark.read.parquet(args.output)
    output_count = readback.count()
    output_payload = readback.collect()[0].payload
    output_bytes = sum(
        status.getLen()
        for status in fs.listStatus(output_path)
        if status.isFile()
    )

    spark_read_ok = input_count == EXPECTED_INPUT_LINES and input_payload.strip() != ""
    spark_write_ok = (
        output_count == 1
        and output_payload == input_payload
        and output_bytes > 0
    )
    result = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "spark_version": spark.version,
        "spark_master": spark.sparkContext.master,
        "default_fs": hadoop_conf.get("fs.defaultFS"),
        "input_path": args.input,
        "output_path": args.output,
        "input_line_count": input_count,
        "output_row_count": output_count,
        "output_bytes": output_bytes,
        "payload_round_trip_match": output_payload == input_payload,
        "spark_read_ok": spark_read_ok,
        "spark_write_ok": spark_write_ok,
    }

    evidence_path = Path(args.evidence)
    evidence_path.parent.mkdir(parents=True, exist_ok=True)
    evidence_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))

    spark.stop()
    if not (spark_read_ok and spark_write_ok):
        sys.exit(1)


if __name__ == "__main__":
    main()
