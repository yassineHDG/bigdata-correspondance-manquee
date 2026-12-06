"""Build the batch Gold feature table or audit cancellation-status coverage."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from delta.tables import DeltaTable
from pyspark.sql import Window, functions as F

from src.common.features import MAX_METAR_AGE_MIN, compute_connection_features
from src.common.schemas import CONNECTION_FEATURES_SCHEMA, GOLD_CONNECTION_FEATURES_SCHEMA, GOLD_PARTITION_COLUMNS
from src.lakehouse.bronze import spark_session
from src.ml.split import add_split_column

PAIR_COLUMNS = (
    "connection_id", "in_flight_id", "out_flight_id", "hub", "in_crs_dep_ts_utc",
    "in_crs_arr_ts_utc", "out_crs_dep_ts_utc", "in_crs_dep_ts_local", "in_crs_arr_ts_local", "out_crs_dep_ts_local",
)
FLIGHT_COLUMNS = (
    "flight_id", "origin", "dest", "reporting_airline", "distance_mi", "origin_tz",
    "crs_dep_ts_utc", "crs_dep_ts_local", "crs_arr_ts_utc", "arr_ts_utc", "arr_delay_min",
    "prev_flight_id", "origin_metar", "hub_metar",
)
TARGET_COLUMNS = ("missed", "in_arr_delay_min")
GOLD_YEAR = 2024


def cancellation_status(flights):
    return flights.where(F.col("cancelled").isNotNull()).select(
        "flight_id", F.lit("cancellation_status").alias("fact"), F.col("cancelled").cast("double").alias("value"),
        F.lit(None).cast("timestamp").alias("actual_at_utc"),
        (F.col("crs_arr_ts_utc") + F.expr("INTERVAL 24 HOURS")).alias("available_at_utc"),
    ).where(F.col("available_at_utc").isNotNull())


def history_facts(flights, cancellations):
    arrivals = flights.where(F.col("arr_delay_min").isNotNull() & F.col("arr_ts_utc").isNotNull()).select(
        "flight_id", F.lit("arrival_delay").alias("fact"), F.col("arr_delay_min").alias("value"),
        F.col("arr_ts_utc").alias("actual_at_utc"), F.col("arr_ts_utc").alias("available_at_utc"),
    )
    departures = flights.where(F.col("dep_ts_utc").isNotNull()).select(
        "flight_id", F.lit("departure").alias("fact"), F.lit(None).cast("double").alias("value"),
        F.col("dep_ts_utc").alias("actual_at_utc"), F.col("dep_ts_utc").alias("available_at_utc"),
    )
    return arrivals.unionByName(departures).unionByName(cancellations)


def cancellation_coverage(flights, cancellations, decisions):
    """Report the availability of cancellation facts across 30-day route windows at selected T."""
    scopes = flights.sparkSession.createDataFrame([(t,) for t in decisions], "decision_utc timestamp")
    dated = flights.select("flight_id", "origin", "dest", "origin_tz", "crs_dep_ts_local").join(
        cancellations.select("flight_id", "available_at_utc"), "flight_id", "left"
    )
    inventory = dated.agg(
        F.count("*").alias("silver_flights"), F.count("available_at_utc").alias("dated_statuses")
    ).first().asDict()
    windows = dated.crossJoin(F.broadcast(scopes)).withColumn(
        "decision_day", F.to_date(F.from_utc_timestamp("decision_utc", F.col("origin_tz")))
    ).withColumn("scheduled_day", F.to_date("crs_dep_ts_local"))
    counts = windows.where(
        (F.col("scheduled_day") >= F.date_sub("decision_day", 30)) & (F.col("scheduled_day") < F.col("decision_day"))
    ).groupBy("decision_utc", "origin", "dest").agg(
        F.count("*").alias("in_window"),
        F.count(F.when(F.col("available_at_utc") < F.col("decision_utc"), 1)).alias("available_before_t"),
    ).withColumn("coverage", F.col("available_before_t") / F.col("in_window"))
    rows = counts.select(F.date_format("decision_utc", "yyyy-MM-dd'T'HH:mm:ssXXX").alias("decision_utc"), "origin",
                         "dest", "in_window", "available_before_t", "coverage").orderBy("decision_utc", "origin", "dest")
    return {**inventory, "decisions_utc": [t.isoformat() for t in decisions], "routes": [row.asDict() for row in rows.collect()]}


def select_gold_pairs(pairs):
    """Scope connections to the V1 decision year in the UTC Spark session."""
    in_scope = F.year("in_crs_dep_ts_utc") == GOLD_YEAR
    counts = pairs.agg(F.count("*").alias("total"), F.count(F.when(in_scope, 1)).alias("retained")).first()
    print(f"Gold UTC {GOLD_YEAR} scope: {counts.total} Silver pairs, {counts.retained} retained, "
          f"{counts.total - counts.retained} excluded", flush=True)
    return pairs.where(in_scope), counts.retained


def assemble_gold(pairs, features):
    """Join batch targets after feature computation and enforce one row per pair."""
    schema = {field.name: field.dataType for field in CONNECTION_FEATURES_SCHEMA}
    if len(features.columns) != len(schema) or {field.name: field.dataType for field in features.schema} != schema:
        raise ValueError("Feature output differs from CONNECTION_FEATURES_SCHEMA")
    targets = pairs.select("connection_id", "hub", "in_crs_dep_ts_utc", *TARGET_COLUMNS).alias("pairs")
    joined = targets.join(features.alias("features"), "connection_id", "full")
    valid = (F.col("pairs.hub") == F.col("features.hub")) & (
        F.col("pairs.in_crs_dep_ts_utc") == F.col("features.in_crs_dep_ts_utc")
    ) & (F.year("features.in_crs_dep_ts_utc") == GOLD_YEAR) & (F.count("*").over(Window.partitionBy("connection_id")) == 1)
    frame = joined.select(
        F.when(valid, F.col("connection_id")).otherwise(
            F.raise_error(F.concat(F.lit("Invalid or unmatched Gold connection: "), F.coalesce("connection_id", F.lit("null"))))
        ).alias("connection_id"),
        *(F.col(f"features.{name}").alias(name) for name in schema if name != "connection_id"), *TARGET_COLUMNS,
    ).withColumn("year", F.year("in_crs_dep_ts_utc")).withColumn("month", F.month("in_crs_dep_ts_utc"))
    return add_split_column(frame).select(*GOLD_CONNECTION_FEATURES_SCHEMA.fieldNames())


def build(spark, data_dir, decisions, max_metar_age_min, coverage_only):
    start = perf_counter()
    root = data_dir / "gold"
    output = root / "ml_connection_features"
    if not coverage_only and output.exists():
        raise FileExistsError(output)
    flights = spark.read.format("delta").load(str(data_dir / "silver/flights"))
    flights = flights.select(*FLIGHT_COLUMNS, "dep_ts_utc", "cancelled")
    cancellations = cancellation_status(flights)
    audit = cancellation_coverage(flights, cancellations, decisions)
    root.mkdir(parents=True, exist_ok=True)
    (root / "cancellation-coverage.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
    print(f"Coverage audit: {audit['dated_statuses']}/{audit['silver_flights']} dated statuses in {perf_counter() - start:.2f} s", flush=True)
    if coverage_only:
        return
    pairs = spark.read.format("delta").load(str(data_dir / "silver/connections")).select(*PAIR_COLUMNS, *TARGET_COLUMNS)
    pairs, expected_rows = select_gold_pairs(pairs)
    features = compute_connection_features(
        pairs.select(*PAIR_COLUMNS), flights.select(*FLIGHT_COLUMNS), history_facts(flights, cancellations),
        max_metar_age_min=max_metar_age_min,
    )
    with TemporaryDirectory(prefix=".gold-", dir=root) as directory:
        staging = Path(directory) / output.name
        assemble_gold(pairs, features).write.format("delta").partitionBy(*GOLD_PARTITION_COLUMNS).save(str(staging))
        metrics = DeltaTable.forPath(spark, str(staging)).history(1).first().operationMetrics
        written = int(metrics["numOutputRows"])
        if written != expected_rows:
            raise RuntimeError(f"Gold row count mismatch: expected {expected_rows}, wrote {written}")
        staging.rename(output)
    print(f"Gold rows written: {written} in {perf_counter() - start:.2f} s", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--spark-memory", default="2g")
    parser.add_argument("--coverage-at", type=datetime.fromisoformat, action="append", required=True, metavar="UTC_TIMESTAMP")
    parser.add_argument("--coverage-only", action="store_true")
    parser.add_argument("--max-metar-age-min", type=float)
    args = parser.parse_args()
    if any(t.utcoffset() != timezone.utc.utcoffset(t) for t in args.coverage_at):
        parser.error("--coverage-at requires an explicit UTC offset")
    age = args.max_metar_age_min
    if not args.coverage_only and age != MAX_METAR_AGE_MIN:
        parser.error(f"Gold V1 requires --max-metar-age-min {MAX_METAR_AGE_MIN}")
    spark = spark_session(args.spark_memory)
    spark.conf.set("spark.sql.shuffle.partitions", "96")
    try:
        build(spark, args.data_dir.resolve(), sorted(set(args.coverage_at)), age, args.coverage_only)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
