"""Measure the age at T of the last METAR before T, to choose max_metar_age_min.

Usage:
    python -B -m src.ml.metar_age --data-dir data --spark-memory 2g

Reads data/silver/flights (inbound flights to the hubs, where origin_metar and
hub_metar are set) and writes data/gold/metar-age.json. Nothing is written to Git.
"""

import argparse
import json
from pathlib import Path

from pyspark.sql import functions as F
import yaml

from src.lakehouse.bronze import spark_session

QUANTILES = (0.5, 0.9, 0.95, 0.99, 0.999)
THRESHOLDS_MIN = (60, 90, 120, 180, 360)


def age_minutes(report):
    return (F.unix_micros("crs_dep_ts_utc") - F.unix_micros(F.col(report).getField("observed_at_utc"))) / 60_000_000.0


def measure(flights, hubs):
    inbound = flights.where(F.col("dest").isin(hubs))
    summary = {"inbound_flights": inbound.count()}
    for side in ("origin", "hub"):
        ages = inbound.select(age_minutes(f"{side}_metar").alias("age"))
        stats = ages.agg(
            F.count("age").alias("with_report"), F.min("age").alias("min"), F.max("age").alias("max"),
            F.percentile("age", list(QUANTILES)).alias("quantiles"),
            *(F.count(F.when(F.col("age") > t, 1)).alias(f"older_than_{t}") for t in THRESHOLDS_MIN),
        ).first().asDict()
        stats["quantiles"] = dict(zip((f"p{q * 100:g}" for q in QUANTILES), stats["quantiles"] or []))
        for t in THRESHOLDS_MIN:
            stats[f"older_than_{t}_rate"] = (
                stats[f"older_than_{t}"] / stats["with_report"] if stats["with_report"] else None
            )
        summary[side] = stats
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--config", type=Path, default=Path("config/perimeter.yaml"))
    parser.add_argument("--spark-memory", default="2g")
    args = parser.parse_args()
    hubs = yaml.safe_load(args.config.read_text(encoding="utf-8"))["hubs"]
    spark = spark_session(args.spark_memory)
    try:
        flights = spark.read.format("delta").load(str(args.data_dir.resolve() / "silver/flights"))
        summary = measure(flights, hubs)
    finally:
        spark.stop()
    output = args.data_dir / "gold" / "metar-age.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(summary, indent=2)
    output.write_text(text + "\n", encoding="utf-8")
    print(text, flush=True)


if __name__ == "__main__":
    main()
