"""Score the validation split (October 2024) with the registered model v1 and the frozen threshold.

The test split is never read: rows are restricted to the validation months before anything else
touches the data, and the job has no option to choose another split. Scores go to their own
Delta table (gold/connection_scores_valid), never to gold/connection_scores, so no alert is
published. No training, no registry change: the model, its calibration and the threshold come from
the registered version named in config/thresholds.yaml.

  python -B -m src.ml.scoring_batch --gold <run>/gold/ml_connection_features
"""

import argparse
import json
import time
from pathlib import Path

import yaml
from pyspark import StorageLevel
from pyspark.sql import functions as F

from src.lakehouse.gold import GOLD_YEAR
from src.ml.config import DECISION_TS_COLUMN, SPLIT_MONTHS
from src.ml.feature_set import FEATURE_COLUMNS, LABEL_COLUMN, NUMERIC_FEATURES
from src.ml.levels import CONFIG_DIR, LEVELS, level_column, load_levels
from src.ml.scoring import score
from src.ml.split import add_split_column

SCORED_SPLIT = "valid"
SCORE_TABLE = "connection_scores_valid"
OUTPUT_COLUMNS = ("connection_id", "hub", DECISION_TS_COLUMN, "raw_score", "score", "decision", "level",
                  "split", "model_version", "run_id", "threshold")


def validation_rows(gold):
    """Rows of the validation months only, selected before any other step reads the data.

    The Gold is partitioned by year and month: the partition filter comes first, so Spark prunes the
    test partitions (November, December) and never opens their files. The UTC decision timestamp is
    checked as well, so a row filed under the wrong partition cannot slip in.
    """
    months = SPLIT_MONTHS[SCORED_SPLIT]
    partitions = (F.col("year") == GOLD_YEAR) & F.col("month").isin(months)
    in_scope = (F.year(DECISION_TS_COLUMN) == GOLD_YEAR) & F.month(DECISION_TS_COLUMN).isin(months)
    rows = add_split_column(gold.where(partitions).where(in_scope)).where(F.col("split") == SCORED_SPLIT)
    keep = ["connection_id", "hub", DECISION_TS_COLUMN, "split", LABEL_COLUMN, *FEATURE_COLUMNS]
    rows = rows.select(*dict.fromkeys(keep))
    for column in NUMERIC_FEATURES:
        rows = rows.withColumn(column, F.col(column).cast("double"))
    return rows


def with_decision_columns(scored, config, high, medium):
    """Add level and provenance columns to the output of src.ml.scoring.score."""
    return (scored.withColumn("level", level_column(high, medium))
            .withColumn("model_version", F.lit(int(config["model_version"])))
            .withColumn("run_id", F.lit(config["run_id"]))
            .withColumn("threshold", F.lit(float(config["threshold"]))))


def summarise(scored):
    """Counts per level with the observed missed rate on labelled pairs, and precision/recall at the high bound.

    The high bound is the frozen threshold, so precision and recall at it come from the level counts.
    """
    rows = {r["level"]: r for r in scored.groupBy("level").agg(
        F.count(F.lit(1)).alias("pairs"), F.count(LABEL_COLUMN).alias("labelled"),
        F.coalesce(F.sum(LABEL_COLUMN), F.lit(0)).alias("missed")).collect()}
    total = sum(r["pairs"] for r in rows.values())
    levels = {}
    for name in LEVELS:
        r = rows.get(name)
        pairs, labelled, missed = (r["pairs"], r["labelled"], int(r["missed"])) if r else (0, 0, 0)
        levels[name] = {"pairs": pairs, "share": pairs / total if total else None, "labelled": labelled,
                        "missed": missed, "missed_rate": missed / labelled if labelled else None}
    tp = levels["high"]["missed"]
    fp = levels["high"]["labelled"] - tp
    fn = levels["medium"]["missed"] + levels["low"]["missed"]
    return {"pairs": total, "levels": levels,
            "at_threshold": {"tp": tp, "fp": fp, "fn": fn,
                             "precision": tp / (tp + fp) if tp + fp else None,
                             "recall": tp / (tp + fn) if tp + fn else None}}


def check_output(output, overwrite):
    """Only the dedicated validation scores table may be written, and replaced only with --overwrite."""
    if output.name != SCORE_TABLE:
        raise SystemExit(f"the output must be a folder named {SCORE_TABLE}, got {output.name}")
    if output.exists() and not overwrite:
        raise SystemExit(f"{output} exists: pass --overwrite to replace it")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--gold", type=Path, required=True, help="ml_connection_features Delta table of a run")
    parser.add_argument("--output", type=Path, help=f"scores table, a folder named {SCORE_TABLE}; "
                        f"default <gold parent>/{SCORE_TABLE}")
    parser.add_argument("--spark-memory", default="4g")
    parser.add_argument("--overwrite", action="store_true", help=f"replace an existing {SCORE_TABLE} table")
    args = parser.parse_args()
    gold = args.gold.resolve()
    output = (args.output or gold.parent / SCORE_TABLE).resolve()
    check_output(output, args.overwrite)

    from delta.tables import DeltaTable

    from src.lakehouse.bronze import spark_session
    from src.ml.scoring_streaming import load_scoring_model

    config = yaml.safe_load((CONFIG_DIR / "thresholds.yaml").read_text())
    high, medium = load_levels()
    started = time.time()
    spark = spark_session(args.spark_memory)
    try:
        model, class_weight, threshold = load_scoring_model(config)
        version = DeltaTable.forPath(spark, str(gold)).history(1).first().version
        print(f"Gold Delta snapshot: version {version}", flush=True)
        frame = spark.read.format("delta").option("versionAsOf", version).load(str(gold))
        scored = with_decision_columns(score(model, validation_rows(frame), class_weight, threshold),
                                       config, high, medium).persist(StorageLevel.DISK_ONLY)
        scored.select(*OUTPUT_COLUMNS).write.format("delta").mode("overwrite").save(str(output))
        summary = summarise(scored)
        scored.unpersist()
    finally:
        spark.stop()
    summary.update({"gold_version": int(version), "output": str(output), "model_version": config["model_version"],
                    "run_id": config["run_id"], "threshold": threshold, "medium_bound": medium,
                    "seconds": round(time.time() - started, 1)})
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
