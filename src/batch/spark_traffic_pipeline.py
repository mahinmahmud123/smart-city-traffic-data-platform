#!/usr/bin/env python3
"""Distributed PySpark batch pipeline for the Smart City Traffic Data Platform.

The job reads Bronze objects from HDFS, applies executable quality rules,
writes Silver Parquet layers, publishes the two batch Gold products
(``traffic_hourly_v1`` and ``traffic_features_v1``), profiles the large-scale
NYC TLC month, and produces SQL analysis evidence. It is intentionally
sequential and uses few shuffle partitions for an 8 GB / 4 GB-Docker host.
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from functools import reduce
from pathlib import Path
from typing import Any

from pyspark import StorageLevel
from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql.types import (
    DoubleType,
    IntegerType,
    StringType,
    StructField,
    StructType,
    TimestampType,
)

try:  # unit tests import the package; spark-submit adds src/batch to sys.path
    from src.batch import rules
except ModuleNotFoundError:  # pragma: no cover - exercised inside the Spark image
    import rules

PRODUCT_VERSION = "1.0.0"
UCI_COLUMNS = (
    "holiday",
    "temp",
    "rain_1h",
    "snow_1h",
    "clouds_all",
    "weather_main",
    "weather_description",
    "date_time",
    "traffic_volume",
)
WEATHER_COLUMNS = (
    "time_local",
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "rain",
    "snowfall",
    "cloud_cover",
    "weather_code",
    "wind_speed_10m",
)
WEATHER_UNITS = {
    "temperature_2m": "celsius",
    "relative_humidity_2m": "percent",
    "precipitation": "millimetre",
    "rain": "millimetre",
    "snowfall": "centimetre",
    "cloud_cover": "percent",
    "weather_code": "WMO code",
    "wind_speed_10m": "kilometre_per_hour",
}
TLC_REQUIRED = (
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
# Source business keys are renamed during standardization; keep the mapping so
# the documented key can still drive deduplication.
TLC_KEY_ALIASES = {
    "tpep_pickup_datetime": "pickup_time",
    "tpep_dropoff_datetime": "dropoff_time",
    "PULocationID": "pickup_location_id",
    "DOLocationID": "dropoff_location_id",
    "passenger_count": "passenger_count",
    "trip_distance": "trip_distance",
    "fare_amount": "fare_amount",
    "total_amount": "total_amount",
    "payment_type": "payment_type",
}


def utc_now() -> str:
    """Return the current UTC timestamp in ISO-8601 form."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def write_json(path: Path, document: Any) -> None:
    """Write a small JSON artifact with a stable key order."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")


def require_columns(frame: DataFrame, required: tuple[str, ...], label: str) -> None:
    """Fail fast when a required source schema is absent.

    Raises:
        ValueError: If required columns are missing.
    """
    missing = sorted(set(required) - set(frame.columns))
    if missing:
        raise ValueError(f"{label} is missing required columns: {missing}")


def hdfs_usage(spark: SparkSession, uri: str) -> dict[str, int]:
    """Return recursive file bytes and file count for an HDFS path."""
    jvm = spark.sparkContext._jvm
    path = jvm.org.apache.hadoop.fs.Path(uri)
    fs = path.getFileSystem(spark.sparkContext._jsc.hadoopConfiguration())
    status = fs.getFileStatus(path)
    if status.isFile():
        return {"bytes": int(status.getLen()), "files": 1}
    total_bytes = 0
    files = 0
    iterator = fs.listFiles(path, True)
    while iterator.hasNext():
        item = iterator.next()
        total_bytes += int(item.getLen())
        files += 1
    return {"bytes": total_bytes, "files": files}


def dataframe_fingerprint(frame: DataFrame) -> dict[str, Any]:
    """Return row count and a deterministic 64-bit hash sum for idempotency."""
    row = frame.agg(
        F.count("*").cast("long").alias("rows"),
        F.sum(F.hash(*[F.col(name) for name in frame.columns])).cast("long").alias("hash_sum"),
    ).collect()[0]
    return {"rows": int(row["rows"] or 0), "hash_sum": int(row["hash_sum"] or 0)}


def build_spark(app_name: str, shuffle_partitions: int, timezone: str) -> SparkSession:
    """Create a memory-bounded Spark session with AQE enabled."""
    spark = (
        SparkSession.builder.appName(app_name)
        .config("spark.sql.session.timeZone", timezone)
        .config("spark.sql.shuffle.partitions", str(shuffle_partitions))
        .config("spark.default.parallelism", str(max(4, shuffle_partitions // 2)))
        .config("spark.sql.adaptive.enabled", "true")
        .config("spark.sql.adaptive.coalescePartitions.enabled", "true")
        .config("spark.sql.adaptive.skewJoin.enabled", "true")
        .config("spark.sql.parquet.compression.codec", "snappy")
        .config("spark.sql.files.maxPartitionBytes", "134217728")
        .config("spark.sql.adaptive.advisoryPartitionSizeInBytes", "67108864")
        .config("spark.speculation", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    return spark


def load_and_validate_uci(spark: SparkSession, path: str) -> DataFrame:
    """Load the UCI CSV and enforce its documented schema."""
    raw = spark.read.option("header", True).option("inferSchema", False).csv(path)
    require_columns(raw, UCI_COLUMNS, "UCI source")
    return raw


def standardize_uci(raw: DataFrame) -> DataFrame:
    """Cast source fields, derive UTC time, and apply quality rules.

    A row may violate several rules; every applicable reason is retained.
    """
    parsed = (
        raw.withColumn(
            "source_local_timestamp",
            F.to_timestamp(F.trim("date_time"), "yyyy-MM-dd HH:mm:ss"),
        )
        .withColumn(
            "event_time_utc",
            F.to_utc_timestamp(F.col("source_local_timestamp"), "Etc/GMT+6"),
        )
        .withColumn("traffic_volume_value", F.expr("try_cast(trim(traffic_volume) AS INT)"))
        .withColumn("temperature_kelvin", F.expr("try_cast(trim(temp) AS DOUBLE)"))
        .withColumn("rain_1h_mm", F.expr("try_cast(trim(rain_1h) AS DOUBLE)"))
        .withColumn("snow_1h_mm", F.expr("try_cast(trim(snow_1h) AS DOUBLE)"))
        .withColumn("cloud_cover_pct", F.expr("try_cast(trim(clouds_all) AS INT)"))
        .withColumn("road_id", F.lit("I94-WB"))
        .withColumn("road_name", F.lit("Interstate 94"))
        .withColumn("district", F.lit("Minnesota"))
        .withColumn("direction", F.lit("westbound"))
        .withColumn("source_id", F.lit("uci_metro_traffic"))
        .withColumn("source_timezone", F.lit("CST fixed UTC-06:00 interpretation"))
        .withColumn("traffic_unit", F.lit("vehicles_per_hour"))
    )
    reasons = F.concat_ws(
        "|",
        F.when(F.col("source_local_timestamp").isNull(), F.lit("invalid_time")),
        F.when(F.col("event_time_utc").isNull(), F.lit("invalid_utc_timestamp")),
        F.when(
            F.col("traffic_volume_value").isNull()
            | (F.col("traffic_volume_value") < rules.UCI_MIN_TRAFFIC_VOLUME)
            | (F.col("traffic_volume_value") > rules.UCI_MAX_TRAFFIC_VOLUME),
            F.lit("invalid_traffic_volume"),
        ),
        F.when(
            F.col("temperature_kelvin").isNull()
            | F.isnan("temperature_kelvin")
            | (F.col("temperature_kelvin") < rules.UCI_MIN_TEMPERATURE_K)
            | (F.col("temperature_kelvin") > rules.UCI_MAX_TEMPERATURE_K),
            F.lit("invalid_temperature"),
        ),
        F.when(
            F.col("rain_1h_mm").isNull() | F.isnan("rain_1h_mm") | (F.col("rain_1h_mm") < 0),
            F.lit("invalid_rain"),
        ),
        F.when(
            F.col("snow_1h_mm").isNull() | F.isnan("snow_1h_mm") | (F.col("snow_1h_mm") < 0),
            F.lit("invalid_snow"),
        ),
        F.when(
            F.col("cloud_cover_pct").isNull()
            | (F.col("cloud_cover_pct") < rules.UCI_MIN_CLOUD_COVER_PCT)
            | (F.col("cloud_cover_pct") > rules.UCI_MAX_CLOUD_COVER_PCT),
            F.lit("invalid_cloud_cover"),
        ),
    )
    return parsed.withColumn("invalid_reason", reasons)


def split_uci(flagged: DataFrame) -> tuple[DataFrame, DataFrame, DataFrame]:
    """Return valid candidates, quarantined rows, and exact duplicates."""
    invalid = flagged.where(F.col("invalid_reason") != "")
    candidates = flagged.where(F.col("invalid_reason") == "")
    source_key = Window.partitionBy("road_id", "event_time_utc").orderBy(
        F.col("traffic_volume_value").asc(), F.col("weather_main").asc_nulls_first()
    )
    ranked = candidates.withColumn("_duplicate_rank", F.row_number().over(source_key))
    accepted = ranked.where(F.col("_duplicate_rank") == 1).drop("_duplicate_rank")
    duplicates = (
        ranked.where(F.col("_duplicate_rank") > 1)
        .drop("_duplicate_rank")
        .withColumn("invalid_reason", F.lit("duplicate_road_hour"))
    )
    return accepted, invalid, duplicates


def build_hourly(accepted: DataFrame, license_note: str) -> DataFrame:
    """Aggregate accepted UCI rows into the road-hour contract."""
    return accepted.groupBy(
        "road_id",
        "road_name",
        "district",
        "direction",
        F.date_trunc("hour", "event_time_utc").alias("window_start_utc"),
    ).agg(
        F.sum("traffic_volume_value").cast("long").alias("traffic_volume_total"),
        F.count("*").cast("long").alias("observation_count"),
    ).select(
        "road_id",
        "road_name",
        "district",
        "direction",
        "window_start_utc",
        "traffic_volume_total",
        "observation_count",
        F.lit(None).cast("double").alias("average_speed_kmh"),
        F.lit("vehicles_per_hour").alias("traffic_unit"),
        F.lit("uci_metro_traffic").alias("source_id"),
        F.lit(license_note).alias("source_license"),
        F.lit("CST fixed UTC-06:00 interpretation").alias("source_timezone"),
        F.lit(PRODUCT_VERSION).alias("product_version"),
    )


def build_features(hourly: DataFrame, accepted: DataFrame) -> tuple[DataFrame, str]:
    """Create time-safe lag features using a chronological 80/20 cutoff.

    The target for an hour is observable only after that hour ends; the lag is
    the immediately preceding hour's volume and is null when that hour is
    missing. No future value or full-dataset statistic is used as a feature.
    """
    cutoff_values = accepted.select(
        F.unix_timestamp("event_time_utc").alias("event_epoch")
    ).approxQuantile("event_epoch", [0.8], 0.01)
    if not cutoff_values:
        raise ValueError("No valid timestamps are available for the temporal split")
    cutoff = datetime.fromtimestamp(cutoff_values[0], tz=timezone.utc)

    history = Window.partitionBy("road_id").orderBy("window_start_utc")
    lagged = (
        hourly.withColumn("previous_hour", F.lag("window_start_utc").over(history))
        .withColumn("previous_volume", F.lag("traffic_volume_total").over(history))
        .withColumn(
            "lag_1_hour_volume",
            F.when(
                F.unix_timestamp("window_start_utc") - F.unix_timestamp("previous_hour") == 3600,
                F.col("previous_volume"),
            ),
        )
    )
    features = lagged.select(
        "road_id",
        F.col("direction"),
        "window_start_utc",
        F.hour("window_start_utc").cast("int").alias("hour_of_day_utc"),
        (((F.dayofweek("window_start_utc") + 5) % 7) + 1).cast("int").alias("day_of_week_utc"),
        F.month("window_start_utc").cast("int").alias("month_utc"),
        F.when(
            (((F.dayofweek("window_start_utc") + 5) % 7) + 1) >= 6, F.lit(True)
        )
        .otherwise(F.lit(False))
        .alias("is_weekend_utc"),
        F.when(
            F.col("traffic_volume_total") < rules.TRAFFIC_VOLUME_LOW_MAX, F.lit("low")
        )
        .when(F.col("traffic_volume_total") < rules.TRAFFIC_VOLUME_MEDIUM_MAX, F.lit("medium"))
        .otherwise(F.lit("high"))
        .alias("traffic_volume_category"),
        F.col("traffic_volume_total").alias("traffic_volume_target"),
        "lag_1_hour_volume",
        F.col("lag_1_hour_volume").isNotNull().alias("lag_1_hour_available"),
        F.lit(
            "observed volume during this UTC hour; prediction made at the beginning of the hour"
        ).alias("target_definition"),
        F.when(F.col("window_start_utc") < F.lit(cutoff).cast("timestamp"), F.lit("train"))
        .otherwise(F.lit("test"))
        .alias("temporal_split"),
        F.lit(f"Chronological 80/20 split; approximate UTC cutoff {cutoff.isoformat()}").alias(
            "temporal_split_note"
        ),
        F.lit(PRODUCT_VERSION).alias("product_version"),
    )
    return features, cutoff.isoformat()


def standardize_tlc(raw: DataFrame) -> DataFrame:
    """Cast TLC fields, derive analytical columns, and flag quality failures."""
    parsed = (
        raw.select(
            F.to_timestamp("tpep_pickup_datetime").alias("pickup_time"),
            F.to_timestamp("tpep_dropoff_datetime").alias("dropoff_time"),
            F.col("PULocationID").cast("int").alias("pickup_location_id"),
            F.col("DOLocationID").cast("int").alias("dropoff_location_id"),
            F.col("passenger_count").cast("int").alias("passenger_count"),
            F.col("trip_distance").cast("double").alias("trip_distance"),
            F.col("fare_amount").cast("double").alias("fare_amount"),
            F.col("total_amount").cast("double").alias("total_amount"),
            F.col("payment_type").cast("int").alias("payment_type"),
        )
        .withColumn("pickup_date", F.to_date("pickup_time"))
        .withColumn(
            "trip_duration_minutes",
            F.round(
                (F.unix_timestamp("dropoff_time") - F.unix_timestamp("pickup_time")) / 60.0,
                3,
            ),
        )
        .withColumn("pickup_hour", F.hour("pickup_time").cast("int"))
        .withColumn(
            "pickup_day_of_week",
            (((F.dayofweek("pickup_time") + 5) % 7) + 1).cast("int"),
        )
        .withColumn(
            "average_speed_mph",
            F.when(
                F.col("trip_duration_minutes") > 0,
                F.round(F.col("trip_distance") / (F.col("trip_duration_minutes") / 60.0), 2),
            ),
        )
        .withColumn("source_id", F.lit("nyc_tlc_trips"))
    )
    reasons = F.concat_ws(
        "|",
        F.when(F.col("pickup_time").isNull() | F.col("dropoff_time").isNull(), F.lit("invalid_time")),
        F.when(
            F.col("pickup_date").isNull()
            | (F.col("pickup_date") < F.lit(rules.TLC_MIN_PICKUP_DATE))
            | (F.col("pickup_date") >= F.lit(rules.TLC_MAX_PICKUP_DATE_EXCLUSIVE)),
            F.lit("pickup_outside_period"),
        ),
        F.when(F.col("trip_duration_minutes") <= 0, F.lit("nonpositive_duration")),
        F.when(
            F.col("trip_duration_minutes") > rules.TLC_MAX_DURATION_MINUTES,
            F.lit("implausible_duration"),
        ),
        F.when(
            F.col("trip_distance").isNull()
            | (F.col("trip_distance") < 0)
            | (F.col("trip_distance") > rules.TLC_MAX_TRIP_DISTANCE_MILES),
            F.lit("invalid_trip_distance"),
        ),
        F.when(
            F.col("fare_amount").isNull()
            | (F.col("fare_amount") < 0)
            | (F.col("fare_amount") > rules.TLC_MAX_FARE_USD),
            F.lit("invalid_fare_amount"),
        ),
        F.when(
            F.col("pickup_location_id").isNull()
            | F.col("dropoff_location_id").isNull()
            | (F.col("pickup_location_id") < rules.TLC_MIN_LOCATION_ID)
            | (F.col("pickup_location_id") > rules.TLC_MAX_LOCATION_ID)
            | (F.col("dropoff_location_id") < rules.TLC_MIN_LOCATION_ID)
            | (F.col("dropoff_location_id") > rules.TLC_MAX_LOCATION_ID),
            F.lit("invalid_location_id"),
        ),
    )
    return parsed.withColumn("invalid_reason", reasons)


def write_csv_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write collected SQL rows as CSV without requiring pandas on Spark nodes."""
    import csv

    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run(args: argparse.Namespace) -> dict[str, Any]:
    """Execute the batch pipeline and return a machine-readable summary."""
    started = utc_now()
    timer = time.monotonic()
    reports = Path(args.report_dir)
    samples = Path(args.sample_dir)
    reports.mkdir(parents=True, exist_ok=True)
    samples.mkdir(parents=True, exist_ok=True)

    spark = build_spark(args.app_name, args.shuffle_partitions, args.timezone)
    summary: dict[str, Any] = {"started_at_utc": started, "job": "spark_traffic_pipeline"}
    t03_only = args.mode == "t03"
    analytics_root = f"{args.gold_uri}/t03_analytics"
    product_root = analytics_root if t03_only else args.gold_uri
    stage_metrics: dict[str, Any] = {}
    fingerprints: dict[str, Any] = {}
    uci_silver_uri = f"{args.silver_uri}/uci_traffic_clean"
    weather_silver_uri = f"{args.silver_uri}/weather_hourly_clean"
    tlc_silver_uri = f"{args.silver_uri}/tlc_trips_clean"
    hourly_uri = (
        f"{analytics_root}/traffic_hourly"
        if t03_only
        else f"{args.gold_uri}/products/traffic_hourly_v1"
    )
    features_uri = (
        f"{analytics_root}/traffic_features"
        if t03_only
        else f"{args.gold_uri}/products/traffic_features_v1"
    )
    tlc_daily_uri = (
        f"{analytics_root}/tlc_daily_zone"
        if t03_only
        else f"{args.gold_uri}/products/tlc_daily_zone_v1"
    )
    sql_output_root = f"{analytics_root}/sql" if t03_only else f"{args.gold_uri}/analytics"
    try:
        uci_manifest = json.loads(Path(args.uci_manifest).read_text(encoding="utf-8"))
        license_note = str(uci_manifest.get("license", "CC BY 4.0"))

        # ---------- UCI traffic: validate, quarantine, deduplicate ----------
        uci_start = time.monotonic()
        raw_uci = load_and_validate_uci(spark, args.uci_csv)
        flagged = standardize_uci(raw_uci)
        accepted, invalid, duplicates = split_uci(flagged)
        accepted.persist(StorageLevel.MEMORY_AND_DISK)
        counts = flagged.agg(
            F.count("*").alias("raw"),
            F.sum(F.when(F.col("invalid_reason") != "", 1).otherwise(0)).alias("invalid"),
        ).collect()[0]
        reason_counts = {
            row["reason"]: row["count"]
            for row in flagged.where(F.col("invalid_reason") != "")
            .select(F.explode(F.split("invalid_reason", "\\|")).alias("reason"))
            .groupBy("reason")
            .count()
            .collect()
        }
        accepted_count = accepted.count()
        duplicate_count = duplicates.count()
        reconciliation = counts["raw"] == accepted_count + int(counts["invalid"]) + duplicate_count
        if not reconciliation:
            raise AssertionError(
                f"UCI reconciliation failed: raw={counts['raw']} accepted={accepted_count} "
                f"invalid={counts['invalid']} duplicate={duplicate_count}"
            )

        # Bronze already preserves the original CSV. Silver is typed and clean.
        accepted.write.mode("overwrite").partitionBy("direction").parquet(uci_silver_uri)
        invalid.write.mode("overwrite").parquet(f"{product_root}/quality/uci_quarantined")
        duplicates.write.mode("overwrite").parquet(f"{product_root}/quality/uci_duplicates")

        hourly = build_hourly(accepted, license_note)
        features, cutoff = build_features(hourly, accepted)
        hourly_count, feature_count = hourly.count(), features.count()
        if hourly_count != feature_count:
            raise AssertionError("Hourly and feature product row counts diverged")

        hourly.write.mode("overwrite").partitionBy("direction").parquet(hourly_uri)
        features.write.mode("overwrite").partitionBy("temporal_split").parquet(features_uri)
        readback_hourly = spark.read.parquet(hourly_uri).count()
        readback_features = spark.read.parquet(features_uri).count()
        if readback_hourly != hourly_count or readback_features != feature_count:
            raise AssertionError(
                f"Product read-back mismatch: hourly={readback_hourly}/{hourly_count} "
                f"features={readback_features}/{feature_count}"
            )

        hourly.limit(200).coalesce(1).write.mode("overwrite").parquet(
            str(samples / "traffic_hourly_sample.parquet")
        )
        features.limit(200).coalesce(1).write.mode("overwrite").parquet(
            str(samples / "traffic_features_sample.parquet")
        )

        fingerprints["uci_traffic_clean"] = dataframe_fingerprint(accepted)
        fingerprints["traffic_hourly"] = dataframe_fingerprint(hourly)
        fingerprints["traffic_features"] = dataframe_fingerprint(features)

        uci_plan = features._jdf.queryExecution().toString()
        (reports / "traffic_features_physical_plan.txt").write_text(uci_plan, encoding="utf-8")

        uci_usage = hdfs_usage(spark, uci_silver_uri)
        stage_metrics["uci"] = {
            "input_rows": int(counts["raw"]),
            "accepted_rows": accepted_count,
            "invalid_rows": int(counts["invalid"]),
            "duplicate_rows": duplicate_count,
            "output_rows": readback_hourly,
            "output_bytes": uci_usage["bytes"],
            "output_files": uci_usage["files"],
            "seconds": round(time.monotonic() - uci_start, 3),
        }

        # ---------- Open-Meteo: typed silver weather, no traffic join ----------
        weather_start = time.monotonic()
        weather_raw = spark.read.option("header", True).option("inferSchema", False).csv(
            args.weather_csv
        )
        require_columns(weather_raw, WEATHER_COLUMNS, "Open-Meteo source")
        weather_input_count = weather_raw.count()
        weather_typed = (
            weather_raw.select(
                F.to_timestamp(F.col("time_local"), "yyyy-MM-dd'T'HH:mm").alias(
                    "source_local_timestamp"
                ),
                *[
                    F.col(name).cast("double")
                    for name in WEATHER_COLUMNS
                    if name != "time_local"
                ],
            )
            .withColumn(
                "event_time_utc",
                F.to_utc_timestamp(F.col("source_local_timestamp"), "America/Chicago"),
            )
            .withColumn("source_id", F.lit("open_meteo_archive"))
            .withColumn("year", F.year("event_time_utc"))
        )
        weather_invalid_time = weather_typed.where(F.col("event_time_utc").isNull()).count()
        weather = weather_typed.where(F.col("event_time_utc").isNotNull())
        measurement_columns = [name for name in WEATHER_COLUMNS if name != "time_local"]
        null_row = weather.agg(
            *[
                F.sum(F.when(F.col(name).isNull(), 1).otherwise(0)).alias(name)
                for name in measurement_columns
            ]
        ).collect()[0]
        weather_null_counts = {
            name: int(null_row[name] or 0) for name in measurement_columns
        }
        weather_count = weather.count()
        weather_reconciliation = weather_input_count == weather_count + weather_invalid_time
        if not weather_reconciliation:
            raise AssertionError(
                f"Weather reconciliation failed: input={weather_input_count} "
                f"accepted={weather_count} invalid_time={weather_invalid_time}"
            )
        weather.write.mode("overwrite").partitionBy("year").parquet(weather_silver_uri)
        weather_readback = spark.read.parquet(weather_silver_uri).count()
        if weather_count != weather_readback:
            raise AssertionError("Weather silver read-back count mismatch")

        fingerprints["weather_hourly_clean"] = dataframe_fingerprint(weather)
        weather_usage = hdfs_usage(spark, weather_silver_uri)
        stage_metrics["weather"] = {
            "input_rows": weather_input_count,
            "accepted_rows": weather_count,
            "invalid_rows": weather_invalid_time,
            "duplicate_rows": 0,
            "output_rows": weather_readback,
            "output_bytes": weather_usage["bytes"],
            "output_files": weather_usage["files"],
            "seconds": round(time.monotonic() - weather_start, 3),
        }

        # ---------- NYC TLC: large-scale validation and distinct-key accounting ----------
        tlc_start = time.monotonic()
        tlc_raw = spark.read.parquet(args.tlc_parquet)
        require_columns(tlc_raw, TLC_REQUIRED, "TLC source")
        tlc_flagged = standardize_tlc(tlc_raw)
        tlc_flagged.persist(StorageLevel.MEMORY_AND_DISK)
        tlc_counts = tlc_flagged.agg(
            F.count("*").alias("raw"),
            F.sum(F.when(F.col("invalid_reason") != "", 1).otherwise(0)).alias("invalid"),
        ).collect()[0]
        tlc_reason_counts = {
            row["reason"]: row["count"]
            for row in tlc_flagged.where(F.col("invalid_reason") != "")
            .select(F.explode(F.split("invalid_reason", "\\|")).alias("reason"))
            .groupBy("reason")
            .count()
            .collect()
        }
        tlc_valid = tlc_flagged.where(F.col("invalid_reason") == "")
        tlc_valid_count = tlc_valid.count()
        tlc_keys = [
            TLC_KEY_ALIASES.get(key.strip(), key.strip())
            for key in (
                args.tlc_business_keys
                if isinstance(args.tlc_business_keys, list)
                else args.tlc_business_keys.split(",")
            )
            if key.strip()
        ]
        tlc_clean = tlc_valid.dropDuplicates(tlc_keys)
        tlc_clean.persist(StorageLevel.MEMORY_AND_DISK)
        tlc_accepted = tlc_clean.count()
        tlc_duplicates = tlc_valid_count - tlc_accepted
        tlc_reconciliation = int(tlc_counts["raw"]) == tlc_accepted + int(tlc_counts["invalid"]) + tlc_duplicates
        if not tlc_reconciliation:
            raise AssertionError(
                f"TLC reconciliation failed: raw={tlc_counts['raw']} accepted={tlc_accepted} "
                f"invalid={tlc_counts['invalid']} duplicate={tlc_duplicates}"
            )
        if tlc_accepted < 1_000_000:
            raise AssertionError(f"Large-scale requirement not met: {tlc_accepted:,} distinct records")

        tlc_clean.write.mode("overwrite").partitionBy("pickup_date").parquet(tlc_silver_uri)
        tlc_quarantine = tlc_flagged.where(F.col("invalid_reason") != "")
        tlc_quarantine.limit(5000).write.mode("overwrite").parquet(
            f"{product_root}/quality/tlc_quarantined_sample"
        )
        tlc_silver = spark.read.parquet(tlc_silver_uri)
        tlc_silver_count = tlc_silver.count()
        if tlc_silver_count != tlc_accepted:
            raise AssertionError(
                f"TLC silver read-back mismatch: {tlc_silver_count} != {tlc_accepted}"
            )
        tlc_flagged.unpersist()
        tlc_clean.unpersist()

        tlc_daily = tlc_silver.groupBy("pickup_date", "pickup_location_id").agg(
            F.count("*").cast("long").alias("trip_count"),
            # Decimal arithmetic is exact and order-independent, so repeated runs
            # produce byte-identical staging rows (plain double AVG/SUM can vary
            # in the last bits with shuffle order).
            F.round(F.avg(F.col("trip_distance").cast("decimal(12,3)")), 3).alias(
                "average_trip_distance_miles"
            ),
            F.round(F.avg(F.col("fare_amount").cast("decimal(12,2)")), 2).alias(
                "average_fare_usd"
            ),
            F.round(F.sum(F.col("total_amount").cast("decimal(14,2)")), 2).alias(
                "total_amount_usd"
            ),
            F.sum(F.col("passenger_count").cast("long")).cast("long").alias(
                "passenger_count_total"
            ),
        )
        tlc_daily.write.mode("overwrite").partitionBy("pickup_date").parquet(tlc_daily_uri)
        tlc_daily_count = tlc_daily.count()
        tlc_daily_readback = spark.read.parquet(tlc_daily_uri).count()
        if tlc_daily_count != tlc_daily_readback:
            raise AssertionError("TLC daily product read-back mismatch")
        tlc_daily_plan = tlc_daily._jdf.queryExecution().toString()
        (reports / "tlc_daily_physical_plan.txt").write_text(tlc_daily_plan, encoding="utf-8")

        tlc_silver.limit(200).coalesce(1).write.mode("overwrite").parquet(
            str(samples / "tlc_trips_clean_sample.parquet")
        )
        tlc_daily.limit(200).coalesce(1).write.mode("overwrite").parquet(
            str(samples / "tlc_daily_zone_sample.parquet")
        )

        fingerprints["tlc_trips_clean"] = dataframe_fingerprint(tlc_silver)
        fingerprints["tlc_daily_zone"] = dataframe_fingerprint(tlc_daily)
        tlc_usage = hdfs_usage(spark, tlc_silver_uri)
        stage_metrics["tlc"] = {
            "input_rows": int(tlc_counts["raw"]),
            "accepted_rows": tlc_accepted,
            "invalid_rows": int(tlc_counts["invalid"]),
            "duplicate_rows": tlc_duplicates,
            "output_rows": tlc_silver_count,
            "output_aggregate_rows": tlc_daily_readback,
            "output_bytes": tlc_usage["bytes"],
            "output_files": tlc_usage["files"],
            "seconds": round(time.monotonic() - tlc_start, 3),
        }

        # ---------- SQL analyses (T06) ----------
        hourly.createOrReplaceTempView("traffic_hourly")
        features.createOrReplaceTempView("traffic_features")
        tlc_silver.createOrReplaceTempView("tlc_trips")

        analyses = {
            "q1_hourly_volume_profile": """
                SELECT HOUR(window_start_utc) AS hour_of_day_utc,
                       COUNT(*) AS hour_buckets,
                       ROUND(AVG(traffic_volume_total), 2) AS avg_volume,
                       MAX(traffic_volume_total) AS max_volume
                FROM traffic_hourly
                GROUP BY HOUR(window_start_utc)
                ORDER BY hour_of_day_utc
            """,
            "q2_weekday_weekend": """
                SELECT CASE WHEN day_of_week_utc IN (6, 7) THEN 'weekend' ELSE 'weekday' END AS day_class,
                       COUNT(*) AS observations,
                       ROUND(AVG(traffic_volume_target), 2) AS avg_volume
                FROM traffic_features
                GROUP BY CASE WHEN day_of_week_utc IN (6, 7) THEN 'weekend' ELSE 'weekday' END
                ORDER BY day_class
            """,
            "q3_monthly_traffic_distribution": """
                SELECT DATE_TRUNC('month', window_start_utc) AS month_start,
                       COUNT(*) AS observations,
                       ROUND(AVG(traffic_volume_total), 2) AS avg_volume,
                       SUM(traffic_volume_total) AS total_volume
                FROM traffic_hourly
                GROUP BY DATE_TRUNC('month', window_start_utc)
                ORDER BY month_start
            """,
            "q4_tlc_daily_trips": """
                SELECT pickup_date,
                       COUNT(*) AS trips,
                       ROUND(AVG(trip_distance), 3) AS avg_distance_miles,
                       ROUND(SUM(total_amount), 2) AS total_amount_usd
                FROM tlc_trips
                GROUP BY pickup_date
                ORDER BY pickup_date
            """,
            "q5_tlc_weekday_weekend": """
                SELECT CASE WHEN dayofweek(pickup_date) IN (1, 7) THEN 'weekend' ELSE 'weekday' END AS day_class,
                       COUNT(*) AS trips,
                       ROUND(AVG(trip_distance), 3) AS avg_distance_miles
                FROM tlc_trips
                GROUP BY CASE WHEN dayofweek(pickup_date) IN (1, 7) THEN 'weekend' ELSE 'weekday' END
                ORDER BY day_class
            """,
        }
        sql_dir = reports / "sql"
        sql_dir.mkdir(parents=True, exist_ok=True)
        analysis_summary: dict[str, Any] = {}
        for name, query in analyses.items():
            analysis_start = time.monotonic()
            frame = spark.sql(query)
            rows = [row.asDict(recursive=True) for row in frame.collect()]
            elapsed = round(time.monotonic() - analysis_start, 3)
            write_csv_rows(sql_dir / f"{name}.csv", rows)
            (sql_dir / f"{name}.sql").write_text(query.strip() + "\n", encoding="utf-8")
            (sql_dir / f"{name}_plan.txt").write_text(
                frame._jdf.queryExecution().toString(), encoding="utf-8"
            )
            frame.write.mode("overwrite").parquet(f"{sql_output_root}/{name}")
            analysis_summary[name] = {"rows": len(rows), "elapsed_seconds": elapsed}

        # ---------- Quality, lineage, and run manifests ----------
        quality = {
            "generated_at_utc": utc_now(),
            "uci": {
                "source_id": "uci_metro_traffic",
                "input_rows": int(counts["raw"]),
                "accepted_rows": accepted_count,
                "quarantined_rows": int(counts["invalid"]),
                "duplicate_rows": duplicate_count,
                "reconciliation_passed": reconciliation,
                "reasons": reason_counts,
                "rules": [
                    {"rule": "required_schema", "severity": "fatal"},
                    {"rule": "valid_local_timestamp", "severity": "quarantine"},
                    {"rule": "traffic_volume_nonnegative_and_bounded", "severity": "quarantine"},
                    {"rule": "temperature_kelvin_range_200_340", "severity": "quarantine"},
                    {"rule": "rain_snow_nonnegative", "severity": "quarantine"},
                    {"rule": "cloud_cover_0_100", "severity": "quarantine"},
                    {"rule": "duplicate_road_hour", "severity": "duplicate"},
                ],
                "source_sha256": uci_manifest.get("profile_sha256"),
            },
            "tlc": {
                "source_id": "nyc_tlc_trips",
                "input_rows": int(tlc_counts["raw"]),
                "accepted_rows": tlc_accepted,
                "quarantined_rows": int(tlc_counts["invalid"]),
                "duplicate_rows": tlc_duplicates,
                "reconciliation_passed": tlc_reconciliation,
                "reasons": tlc_reason_counts,
                "distinct_business_records": tlc_accepted,
                "business_key": args.tlc_business_keys,
                "rules": [
                    {"rule": "valid_timestamps", "severity": "quarantine"},
                    {"rule": "pickup_inside_published_month", "severity": "quarantine"},
                    {"rule": "positive_trip_duration", "severity": "quarantine"},
                    {"rule": "trip_distance_0_500_miles", "severity": "quarantine"},
                    {"rule": "fare_amount_0_2000_usd", "severity": "quarantine"},
                    {"rule": "location_id_1_265", "severity": "quarantine"},
                    {"rule": "duplicate_composite_business_key", "severity": "duplicate"},
                ],
            },
            "weather": {
                "source_id": "open_meteo_archive",
                "accepted_rows": weather_count,
                "readback_rows": weather_readback,
                "notes": "Reanalysis weather; profiled separately and not joined to traffic as a factual alignment.",
            },
        }
        write_json(reports / "quality_report.json", quality)

        lineage = {
            "generated_at_utc": utc_now(),
            "nodes": [
                {"id": "uci_metro_traffic", "layer": "source", "type": "csv_zip",
                 "path": args.uci_csv, "sha256": uci_manifest.get("profile_sha256"),
                 "rows": int(counts["raw"])},
                {"id": "open_meteo_archive", "layer": "source", "type": "api_json",
                 "path": args.weather_csv, "rows": weather_count},
                {"id": "nyc_tlc_trips", "layer": "source", "type": "parquet",
                 "path": args.tlc_parquet, "rows": int(tlc_counts["raw"])},
                {"id": "uci_traffic_clean", "layer": "silver",
                 "path": uci_silver_uri, "rows": accepted_count},
                {"id": "weather_hourly_clean", "layer": "silver",
                 "path": weather_silver_uri, "rows": weather_count},
                {"id": "tlc_trips_clean", "layer": "silver",
                 "path": tlc_silver_uri, "rows": tlc_accepted},
                {"id": "traffic_hourly", "layer": "staging",
                 "path": hourly_uri, "rows": readback_hourly},
                {"id": "traffic_features", "layer": "staging",
                 "path": features_uri, "rows": readback_features},
                {"id": "tlc_daily_zone", "layer": "staging",
                 "path": tlc_daily_uri, "rows": tlc_daily_readback},
            ],
            "edges": [
                {"from": "uci_metro_traffic", "to": "uci_traffic_clean",
                 "operation": "schema validation, type cast, UTC derivation, quarantine, deduplicate"},
                {"from": "uci_traffic_clean", "to": "traffic_hourly_v1",
                 "operation": "group by road and UTC hour; sum hourly volume"},
                {"from": "traffic_hourly_v1", "to": "traffic_features_v1",
                 "operation": "time features, prior-hour lag, chronological 80/20 split"},
                {"from": "nyc_tlc_trips", "to": "tlc_trips_clean",
                 "operation": "schema validation, period/range checks, composite-key deduplication"},
                {"from": "tlc_trips_clean", "to": "tlc_daily_zone_v1",
                 "operation": "daily zone aggregation"},
                {"from": "open_meteo_archive", "to": "weather_hourly_clean",
                 "operation": "type standardization and timezone conversion; no traffic join"},
            ],
        }
        write_json(reports / "lineage.json", lineage)

        summary.update(
            {
                "mode": args.mode,
                "spark_version": spark.version,
                "spark_master": spark.sparkContext.master,
                "app_id": spark.sparkContext.applicationId,
                "reconciliation": {
                    "uci": {
                        "input": int(counts["raw"]),
                        "valid": accepted_count,
                        "invalid": int(counts["invalid"]),
                        "duplicate": duplicate_count,
                        "output": readback_hourly,
                        "balanced": reconciliation,
                    },
                    "weather": {
                        "input": weather_input_count,
                        "valid": weather_count,
                        "invalid": weather_invalid_time,
                        "duplicate": 0,
                        "output": weather_readback,
                        "balanced": weather_reconciliation,
                    },
                    "tlc": {
                        "input": int(tlc_counts["raw"]),
                        "valid": tlc_accepted,
                        "invalid": int(tlc_counts["invalid"]),
                        "duplicate": tlc_duplicates,
                        "output": tlc_silver_count,
                        "balanced": tlc_reconciliation,
                    },
                },
                "stages": stage_metrics,
                "fingerprints": fingerprints,
                "outputs": {
                    "uci_silver": uci_silver_uri,
                    "weather_silver": weather_silver_uri,
                    "tlc_silver": tlc_silver_uri,
                    "traffic_hourly": hourly_uri,
                    "traffic_features": features_uri,
                    "tlc_daily_zone": tlc_daily_uri,
                    "sql_root": sql_output_root,
                },
                "uci": {
                    "input_rows": int(counts["raw"]),
                    "accepted_rows": accepted_count,
                    "quarantined_rows": int(counts["invalid"]),
                    "duplicate_rows": duplicate_count,
                    "reconciliation_passed": reconciliation,
                    "reasons": reason_counts,
                    "hourly_rows": readback_hourly,
                    "feature_rows": readback_features,
                    "temporal_split_cutoff_utc": cutoff,
                },
                "tlc": {
                    "input_rows": int(tlc_counts["raw"]),
                    "accepted_rows": tlc_accepted,
                    "quarantined_rows": int(tlc_counts["invalid"]),
                    "duplicate_rows": tlc_duplicates,
                    "reconciliation_passed": tlc_reconciliation,
                    "distinct_business_records": tlc_accepted,
                    "distinct_target_reached": tlc_accepted >= 1_000_000,
                    "daily_zone_rows": tlc_daily_readback,
                    "reasons": tlc_reason_counts,
                },
                "weather": {
                    "rows": weather_count,
                    "readback_rows": weather_readback,
                    "quarantined_rows": weather_invalid_time,
                    "reconciliation_passed": weather_reconciliation,
                },
                "sql_analyses": analysis_summary,
                "finished_at_utc": utc_now(),
                "elapsed_seconds": round(time.monotonic() - timer, 3),
            }
        )
        write_json(reports / "spark_batch_summary.json", summary)
        write_json(reports / "source_counts.json", {
            "uci_metro_traffic": int(counts["raw"]),
            "nyc_tlc_trips": int(tlc_counts["raw"]),
            "nyc_tlc_distinct_business_records": tlc_accepted,
            "open_meteo_archive": weather_count,
            "large_scale_threshold_reached": tlc_accepted >= 1_000_000,
            "business_key": args.tlc_business_keys,
        })
        return summary
    finally:
        spark.stop()


def main() -> None:
    """Parse CLI arguments and run the batch pipeline."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-name", default="sctp-batch")
    parser.add_argument("--mode", choices=("t03", "full"), default="t03",
                        help="t03 keeps staging outputs under gold/t03_analytics and publishes no T07 products")
    parser.add_argument("--uci-csv", required=True)
    parser.add_argument("--uci-manifest", required=True)
    parser.add_argument("--weather-csv", required=True)
    parser.add_argument("--tlc-parquet", required=True)
    parser.add_argument("--tlc-business-keys", default="tpep_pickup_datetime,tpep_dropoff_datetime,PULocationID,DOLocationID")
    parser.add_argument("--silver-uri", required=True)
    parser.add_argument("--gold-uri", required=True)
    parser.add_argument("--report-dir", required=True)
    parser.add_argument("--sample-dir", required=True)
    parser.add_argument("--shuffle-partitions", type=int, default=8)
    parser.add_argument("--timezone", default="UTC")
    args = parser.parse_args()
    args.tlc_business_keys = [key.strip() for key in args.tlc_business_keys.split(",") if key.strip()]
    print(json.dumps(run(args), indent=2, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
