"""Freeze a deterministic, scoped Gold sample and its aggregates for C."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from delta.tables import DeltaTable
from pyspark.sql import functions as F

from src.common.schemas import GOLD_CONNECTION_FEATURES_SCHEMA, GOLD_SCHEMA_VERSION
from src.lakehouse.bronze import spark_session


def freeze_sample(spark, data_dir, year, month, hub, limit):
    output = data_dir / "sample-gold"
    if output.exists():
        raise FileExistsError(output)
    source = data_dir / "gold/ml_connection_features"
    version = DeltaTable.forPath(spark, str(source)).history(1).first().version
    sample = spark.read.format("delta").option("versionAsOf", version).load(str(source)).where(
        (F.col("year") == year) & (F.col("month") == month) & (F.col("hub") == hub)
    ).select(*GOLD_CONNECTION_FEATURES_SCHEMA.fieldNames()).orderBy("connection_id").limit(limit)
    with TemporaryDirectory(prefix=".sample-gold-", dir=data_dir) as directory:
        stage = Path(directory)
        sample.write.parquet(str(stage / "ml_connection_features"))
        frozen = spark.read.parquet(str(stage / "ml_connection_features"))
        counts = frozen.groupBy("year", "month", "hub", "split").agg(
            F.count("*").alias("pairs"), F.count("missed").alias("labelled"),
            F.count(F.when(F.col("missed") == 1, 1)).alias("missed"),
        )
        rows = sum(row.pairs for row in counts.collect())
        if not rows:
            raise ValueError("No Gold rows in the selected partition")
        counts.write.parquet(str(stage / "aggregates"))
        manifest = {"schema_version": GOLD_SCHEMA_VERSION, "delta_version": version, "year": year, "month": month,
                    "hub": hub, "limit": limit, "rows": rows, "order_by": "connection_id"}
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        stage.rename(output)
    print(json.dumps(manifest), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--month", type=int, choices=range(1, 13), required=True)
    parser.add_argument("--hub", required=True)
    parser.add_argument("--rows", type=int, required=True)
    parser.add_argument("--spark-memory", default="2g")
    args = parser.parse_args()
    if args.rows < 1:
        parser.error("--rows must be positive")
    spark = spark_session(args.spark_memory)
    try:
        freeze_sample(spark, args.data_dir.resolve(), args.year, args.month, args.hub, args.rows)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
