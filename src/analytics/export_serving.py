"""Load small Gold aggregates into the Postgres database that Superset reads.

Superset cannot read Delta, so only aggregates go through here, never the Gold itself.
A Delta Gold (the Airflow run) is aggregated by Spark at its latest snapshot; a plain Parquet
folder (the 5,000-row sample) is aggregated by pandas.
"""
import argparse
import json
import os
from pathlib import Path

import pandas as pd
import yaml
from sqlalchemy import create_engine

DEFAULT_URL = "postgresql+psycopg://vols:vols@127.0.0.1:5433/vols"
FROZEN_RUN = Path(__file__).resolve().parents[2] / "config/thresholds.yaml"
COST_COLUMNS = ("tp", "fp", "fn", "tn", "threshold", "run_id")


def _with_rate(out):
    out = out.astype({"pairs": "int64", "labelled_pairs": "int64", "missed_pairs": "int64"})
    out["missed_rate"] = out["missed_pairs"] / out["labelled_pairs"].where(out["labelled_pairs"] > 0)
    return out


def daily_hub_risk(gold):
    """Missed-connection rate per hub, split and UTC decision day (unlabelled pairs excluded)."""
    day = gold["in_crs_dep_ts_utc"].dt.date.rename("day")
    grouped = gold.groupby([day, "hub", "split"])["missed"]
    return _with_rate(grouped.agg(pairs="size", labelled_pairs="count", missed_pairs="sum").reset_index())


def daily_hub_risk_spark(gold):
    """Same aggregate as daily_hub_risk, computed by Spark; only the small result reaches pandas."""
    from pyspark.sql import functions as F

    out = gold.groupBy(F.to_date("in_crs_dep_ts_utc").alias("day"), "hub", "split").agg(
        F.count(F.lit(1)).alias("pairs"), F.count("missed").alias("labelled_pairs"),
        F.coalesce(F.sum("missed"), F.lit(0)).alias("missed_pairs"))
    return _with_rate(out.toPandas().sort_values(["day", "hub", "split"], ignore_index=True))


def daily_hub_levels_spark(scores):
    """Scored pairs per UTC decision day, hub and split, by risk level, with the share of high-risk pairs.

    Reads only the scores table of src.ml.scoring_batch (October 2024): no Gold row and no label.
    """
    from pyspark.sql import functions as F

    def count_level(name):
        return F.sum((F.col("level") == name).cast("long")).alias(f"{name}_pairs")

    out = scores.groupBy(F.to_date("in_crs_dep_ts_utc").alias("day"), "hub", "split").agg(
        F.count(F.lit(1)).alias("scored_pairs"), count_level("high"), count_level("medium"), count_level("low"))
    out = out.toPandas().sort_values(["day", "hub", "split"], ignore_index=True)
    if set(out["split"]) - {"valid"}:
        raise ValueError(f"scores outside the validation split: {sorted(set(out['split']) - {'valid'})}")
    out = out.astype({c: "int64" for c in ("scored_pairs", "high_pairs", "medium_pairs", "low_pairs")})
    out["high_share"] = out["high_pairs"] / out["scored_pairs"]
    return out


def read_model_cost(path):
    """One row of validation counts at the frozen threshold, from a JSON file of B (no Gold, no label read here).

    The file must name the frozen run and threshold, so counts of another run cannot be loaded by mistake.
    """
    counts = json.loads(Path(path).read_text(encoding="utf-8"))
    missing = [c for c in COST_COLUMNS if c not in counts]
    if missing:
        raise ValueError(f"cost counts file lacks {missing}")
    frozen = yaml.safe_load(FROZEN_RUN.read_text(encoding="utf-8"))
    if (counts["run_id"], counts["threshold"]) != (frozen["run_id"], frozen["threshold"]):
        raise ValueError(f"cost counts are for run {counts['run_id']} at {counts['threshold']}, "
                         f"not the frozen run {frozen['run_id']} at {frozen['threshold']}")
    for name in ("tp", "fp", "fn", "tn"):
        if not isinstance(counts[name], int) or isinstance(counts[name], bool) or counts[name] < 0:
            raise ValueError(f"{name} must be a non-negative integer")
    return pd.DataFrame([{c: counts[c] for c in COST_COLUMNS}])


def read_daily_hub_levels(scores, spark_memory="2g"):
    from delta.tables import DeltaTable
    from src.lakehouse.bronze import spark_session

    spark = spark_session(spark_memory)
    try:
        version = DeltaTable.forPath(spark, str(scores)).history(1).first().version
        print(f"Scores Delta snapshot: version {version}", flush=True)
        frame = spark.read.format("delta").option("versionAsOf", version).load(str(scores))
        return daily_hub_levels_spark(frame.select("in_crs_dep_ts_utc", "hub", "split", "level"))
    finally:
        spark.stop()


def read_daily_hub_risk(gold, spark_memory="2g"):
    if not (gold / "_delta_log").is_dir():
        return daily_hub_risk(pd.read_parquet(gold))
    from delta.tables import DeltaTable
    from src.lakehouse.bronze import spark_session

    spark = spark_session(spark_memory)
    try:
        version = DeltaTable.forPath(spark, str(gold)).history(1).first().version
        print(f"Gold Delta snapshot: version {version}", flush=True)
        frame = spark.read.format("delta").option("versionAsOf", version).load(str(gold))
        return daily_hub_risk_spark(frame.select("in_crs_dep_ts_utc", "hub", "split", "missed"))
    finally:
        spark.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path,
                        help="ml_connection_features: the Delta table of an Airflow run, or the Parquet sample")
    parser.add_argument("--cube", type=Path, help="folder holding risk_cube/ written by src.analytics.cube, "
                        "for example <run>/gold/cube/train")
    parser.add_argument("--scores", type=Path, help="gold/connection_scores_valid written by src.ml.scoring_batch: "
                        "loads the daily_hub_levels table from the scores alone, without reading the Gold")
    parser.add_argument("--cost", type=Path, help="JSON of the validation counts tp, fp, fn, tn at the frozen threshold "
                        "(with threshold and run_id): loads the model_cost_validation table, without reading the Gold")
    parser.add_argument("--spark-memory", default="2g", help="driver memory when the Gold is a Delta table")
    parser.add_argument("--url", default=os.environ.get("SERVING_DB_URL", DEFAULT_URL))
    args = parser.parse_args()
    if not (args.gold or args.scores or args.cube or args.cost):
        parser.error("give at least one of --gold, --scores, --cube and --cost")
    engine = create_engine(args.url)
    tables = {}
    if args.gold:
        tables["daily_hub_risk"] = read_daily_hub_risk(args.gold.resolve(), args.spark_memory)
    if args.scores:
        tables["daily_hub_levels"] = read_daily_hub_levels(args.scores.resolve(), args.spark_memory)
    if args.cost:
        tables["model_cost_validation"] = read_model_cost(args.cost)
    if args.cube:
        tables["risk_cube"] = pd.read_parquet(args.cube / "risk_cube")
    for name, frame in tables.items():
        frame.to_sql(name, engine, if_exists="replace", index=False)
        print(f"{name}: {len(frame)} rows", flush=True)


if __name__ == "__main__":
    main()
