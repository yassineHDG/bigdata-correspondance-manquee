"""Write operator alerts to Gold and publish them on Kafka."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import yaml
from delta.tables import DeltaTable
from pyspark.sql import functions as F
from pyspark.sql.types import DoubleType, IntegerType, StringType, StructField, StructType, TimestampType

from src.alerting.kafka_publication import KafkaAlerts
from src.lakehouse.bronze import spark_session

ROOT = Path(__file__).resolve().parents[2]
DECISION_TIME = "in_crs_dep_ts_utc"
ALERT_SCHEMA = StructType([
    StructField("alert_id", StringType(), False),
    StructField("connection_id", StringType(), False),
    StructField("hub", StringType(), False),
    StructField(DECISION_TIME, TimestampType(), False),
    StructField("score", DoubleType(), False),
    StructField("threshold", DoubleType(), False),
    StructField("run_id", StringType(), False),
    StructField("model_version", IntegerType(), False),
    StructField("decision", IntegerType(), False),
])
ALERT_FIELDS = ALERT_SCHEMA.fieldNames()


def alerts_from_scores(scores, reference):
    eligible = F.col("score") >= F.lit(reference["threshold"])
    consistent = (
        F.col("score").between(0.0, 1.0)
        & (F.col("threshold") == reference["threshold"])
        & (F.col("model_version") == reference["model_version"])
        & (F.col("run_id") == reference["run_id"])
        & (F.col("decision") == eligible.cast("int"))
        & (F.length(F.trim("connection_id")) > 0)
        & (F.length(F.trim("hub")) > 0)
        & F.col(DECISION_TIME).isNotNull()
    )
    key = F.to_json(F.struct("connection_id", F.unix_micros(DECISION_TIME).alias("decision_us"), "model_version"))
    return (
        scores.where(F.when(consistent, eligible).otherwise(
            F.raise_error(F.lit("Score does not match the frozen alert contract")).cast("boolean"),
        ))
        .withColumn("alert_id", F.sha2(key, 256))
        .select(*ALERT_FIELDS)
        .distinct()
    )


def open_alerts_table(spark, output):
    return DeltaTable.createIfNotExists(spark).location(str(output)).addColumns(ALERT_SCHEMA).execute()


def publish_batch(scores, gold, publisher, reference):
    # A batch can contain repeated scores. Keep the canonical Gold row on a replay.
    alerts = alerts_from_scores(scores, reference).persist()
    try:
        if alerts.isEmpty():
            return 0
        if alerts.groupBy("alert_id").count().where(F.col("count") > 1).take(1):
            raise ValueError("Conflicting scores for a single alert ID in the same batch")
        (gold.alias("gold").merge(alerts.alias("incoming"), "gold.alert_id = incoming.alert_id")
         .whenNotMatchedInsertAll().execute())
        rows = gold.toDF().join(alerts.select("alert_id"), "alert_id", "left_semi").select(
            "alert_id", F.to_json(F.struct(*ALERT_FIELDS), {
                "timeZone": "UTC", "timestampFormat": "yyyy-MM-dd'T'HH:mm:ss.SSSSSSXXX",
            }).alias("payload"),
        )
        return publisher.publish(rows.toLocalIterator(prefetchPartitions=False))
    finally:
        alerts.unpersist()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--bootstrap-server", default="127.0.0.1:9092")
    parser.add_argument("--checkpoint-dir", type=Path)
    parser.add_argument("--available-now", action="store_true", help="Publish existing scores and stop")
    args = parser.parse_args()
    root = args.data_dir.resolve()
    checkpoint = (args.checkpoint_dir or root / "streaming-checkpoints" / "alerts").resolve()
    reference = yaml.safe_load((ROOT / "config/thresholds.yaml").read_text())
    memory = yaml.safe_load((ROOT / "config/spark.yaml").read_text())["streaming"]["driver_memory"]
    output = root / "gold" / "connection_alerts"

    spark = spark_session(memory)
    try:
        scores = (spark.readStream.format("delta").option("maxFilesPerTrigger", 1)
                  .load(str(root / "gold" / "connection_scores")))
        with TemporaryDirectory(prefix="vols-alert-index-") as temp:
            with closing(sqlite3.connect(Path(temp) / "ledger.db", check_same_thread=False)) as index:
                publisher = KafkaAlerts(args.bootstrap_server, index)
                gold = open_alerts_table(spark, output)

                def handle(batch, batch_id):
                    published = publish_batch(batch, gold, publisher, reference)
                    print(json.dumps({"batch_id": batch_id, "alerts_published": published}), flush=True)

                writer = scores.writeStream.option("checkpointLocation", str(checkpoint)).foreachBatch(handle)
                trigger = {"availableNow": True} if args.available_now else {"processingTime": "10 seconds"}
                query = writer.trigger(**trigger).start()
                try:
                    query.awaitTermination()
                finally:
                    query.stop()
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
