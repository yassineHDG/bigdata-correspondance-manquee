"""Score Silver connections on scheduled-departure events from Kafka."""

import argparse
import json
import os
from pathlib import Path

import yaml
from delta import configure_spark_with_delta_pip
from pyspark import StorageLevel
from pyspark.sql import SparkSession, functions as F
from pyspark.sql.streaming import StreamingQueryListener

from src.common.features import HISTORY_DAYS, MAX_METAR_AGE_MIN, compute_connection_features
from src.lakehouse.gold import FLIGHT_COLUMNS, GOLD_YEAR, PAIR_COLUMNS, cancellation_status, history_facts
from src.ml.scoring import load_registered, score

ROOT = Path(__file__).resolve().parents[2]
DECISION_TIME = "in_crs_dep_ts_utc"
SCORE_COLUMNS = ("connection_id", "hub", DECISION_TIME, "raw_score", "score", "decision")


class WatermarkMetrics(StreamingQueryListener):
    def onQueryStarted(self, event):
        pass

    def onQueryIdle(self, event):
        pass

    def onQueryTerminated(self, event):
        pass

    def onQueryProgress(self, event):
        progress = event.progress
        print(json.dumps({
            "batch_id": progress.batchId,
            "kafka_input_rows": progress.numInputRows,
            "watermark_utc": progress.eventTime.get("watermark"),
            "late_events_dropped": sum(op.numRowsDroppedByWatermark for op in progress.stateOperators),
        }), flush=True)


def departure_stream(records, watermark_delay):
    parsed = records.select(F.from_json(
        F.col("value").cast("string"), "flight_id STRING, crs_dep_ts_utc TIMESTAMP",
        {"mode": "FAILFAST", "timeZone": "UTC", "timestampFormat": "yyyy-MM-dd'T'HH:mm:ss.SSSSSSXXX"},
    ).alias("event")).select(
        F.col("event.flight_id").alias("flight_id"),
        F.col("event.crs_dep_ts_utc").alias(DECISION_TIME),
    )
    valid = (F.length(F.trim("flight_id")) > 0) & F.col(DECISION_TIME).isNotNull()
    return (parsed.withColumn(DECISION_TIME, F.when(valid, F.col(DECISION_TIME))
                              .otherwise(F.raise_error(F.lit("Invalid scheduled departure event")).cast("timestamp")))
            .withWatermark(DECISION_TIME, watermark_delay)
            .dropDuplicates(["flight_id", DECISION_TIME]))


def score_departures(events, pairs, flights, model, class_weight, threshold, bounds):
    """Select connections by both inbound flight and its scheduled decision instant."""
    low = F.timestamp_micros(F.lit(bounds.low_us))
    high = F.timestamp_micros(F.lit(bounds.high_us))
    scoped_pairs = pairs.where(F.col(DECISION_TIME).between(low, high))
    selected = scoped_pairs.join(
        F.broadcast(events.select(F.col("flight_id").alias("in_flight_id"), DECISION_TIME)),
        ["in_flight_id", DECISION_TIME], "left_semi",
    )
    if selected.isEmpty():
        return None

    # Civil dates at the origin and hub can differ from the UTC date by one day.
    # This coarse slice includes every possible history day; the common module
    # still enforces the exact civil window and availability for each pair's T.
    history = flights.where(F.to_date("crs_dep_ts_local").between(
        F.date_sub(F.to_date(low), HISTORY_DAYS + 1), F.date_add(F.to_date(high), 1),
    ))
    facts = history_facts(history, cancellation_status(history)).where(F.col("available_at_utc") < high)
    features = compute_connection_features(
        selected.select(*PAIR_COLUMNS), flights.select(*FLIGHT_COLUMNS), facts,
        max_metar_age_min=MAX_METAR_AGE_MIN,
    )
    return score(model, features, class_weight, threshold).select(*SCORE_COLUMNS)


def write_batch(events, batch_id, pairs, flights, model, class_weight, threshold, output, provenance, query_id):
    # Consume the complete stateful micro-batch once; reuse its bounded rows.
    events.persist(StorageLevel.MEMORY_AND_DISK)
    try:
        instant = F.unix_micros(DECISION_TIME)
        bounds = events.agg(
            F.count("*").alias("accepted_events"),
            F.min(F.when(F.year(DECISION_TIME) == GOLD_YEAR, instant)).alias("low_us"),
            F.max(F.when(F.year(DECISION_TIME) == GOLD_YEAR, instant)).alias("high_us"),
        ).first()
        computed = 0
        if bounds.low_us is not None:
            scored = score_departures(events, pairs, flights, model, class_weight, threshold, bounds)
            if scored is not None:
                result = scored.select(
                    "*", F.lit(provenance["model_version"]).alias("model_version"),
                    F.lit(provenance["run_id"]).alias("run_id"),
                    F.lit(threshold).alias("threshold"),
                ).persist(StorageLevel.DISK_ONLY)
                try:
                    computed = result.count()
                    (result.write.format("delta").mode("append").option("txnAppId", query_id)
                     .option("txnVersion", batch_id).save(str(output)))
                finally:
                    result.unpersist()
        print(json.dumps({"batch_id": batch_id, "accepted_events": bounds.accepted_events,
                          "scores_computed": computed}), flush=True)
    finally:
        events.unpersist()


def load_scoring_model(config):
    import mlflow

    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"))
    model, class_weight, threshold, run_id = load_registered(config["model_version"])
    if run_id != config["run_id"] or threshold != config["threshold"]:
        raise ValueError(f"Unexpected MLflow run or threshold: {run_id}, {threshold}")
    if mlflow.MlflowClient().get_run(run_id).data.tags.get("threshold_frozen") != "true":
        raise ValueError(f"Run {run_id} has no frozen threshold")
    return model, class_weight, threshold


def create_spark(config):
    # PySpark 3.5.3 from requirements-ml.txt uses Scala 2.12.
    kafka_connector = "org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.3"
    builder = (
        SparkSession.builder.appName("Vols streaming scoring").master(config["master"])
        .config("spark.driver.memory", config["driver_memory"])
        .config("spark.executor.memory", config["executor_memory"])
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", config["shuffle_partitions"])
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        .config("spark.jars.repositories", "https://repo.maven.apache.org/maven2")
        .config("spark.metrics.namespace", "vols")
        .config("spark.sql.streaming.metricsEnabled", "true")
        .config("spark.metrics.conf.*.sink.prometheusServlet.class", "org.apache.spark.metrics.sink.PrometheusServlet")
        .config("spark.metrics.conf.*.sink.prometheusServlet.path", "/metrics/prometheus")
    )
    spark = configure_spark_with_delta_pip(builder, extra_packages=[kafka_connector]).getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    return spark


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--bootstrap-server", default="127.0.0.1:9092")
    parser.add_argument("--checkpoint-dir", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--available-now", action="store_true", help="Score current offsets and stop")
    args = parser.parse_args()
    root = args.data_dir.resolve()
    checkpoint = (args.checkpoint_dir or root / "streaming-checkpoints" / "scores").resolve()
    output = (args.output or root / "gold" / "connection_scores").resolve()
    settings = yaml.safe_load((ROOT / "config" / "spark.yaml").read_text())["streaming"]
    provenance = yaml.safe_load((ROOT / "config" / "thresholds.yaml").read_text())
    spark = create_spark(settings)
    try:
        model, weight, threshold = load_scoring_model(provenance)
        spark.streams.addListener(WatermarkMetrics())
        pairs = spark.read.format("delta").load(str(root / "silver/connections")).select(*PAIR_COLUMNS)
        flights = spark.read.format("delta").load(str(root / "silver/flights")).select(
            *FLIGHT_COLUMNS, "dep_ts_utc", "cancelled",
        )
        records = (spark.readStream.format("kafka")
                   .option("kafka.bootstrap.servers", args.bootstrap_server)
                   .option("subscribe", "vols").option("startingOffsets", "earliest")
                   .option("maxOffsetsPerTrigger", settings["max_offsets_per_trigger"]).load())
        def handle(batch, number):
            # Spark persists the query UUID before invoking foreachBatch.
            query_id = json.loads((checkpoint / "metadata").read_text(encoding="utf-8"))["id"]
            write_batch(batch, number, pairs, flights, model, weight, threshold, output, provenance, query_id)

        writer = (departure_stream(records, settings["watermark_delay"]).writeStream.queryName("vols_scoring")
                  .option("checkpointLocation", str(checkpoint)).foreachBatch(handle))
        trigger = {"availableNow": True} if args.available_now else {"processingTime": settings["trigger_interval"]}
        writer.trigger(**trigger).start().awaitTermination()
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
