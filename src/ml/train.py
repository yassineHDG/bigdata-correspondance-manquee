"""Train the GBT classifier (missed connection) and the GBT regressor
(inbound arrival delay) on the Gold feature table, with MLflow tracking.

Usage:
    python -m src.ml.train --input data/gold/ml_connection_features

MLflow reads its server from the MLFLOW_TRACKING_URI environment variable
(for example sqlite:///mlflow.db in local, or the MLflow service later).
"""

import argparse
import subprocess
import time

from pyspark.ml import Pipeline
from pyspark.ml.classification import GBTClassifier
from pyspark.ml.feature import Imputer, StringIndexer, VectorAssembler
from pyspark.ml.regression import GBTRegressor
from pyspark.sql import functions as F

from src.ml import evaluate
from src.ml.config import GBT_PARAMS, MIN_PRECISION, REGRESSION_TARGET
from src.ml.feature_policy import check_features
from src.ml.feature_set import (
    CATEGORICAL_FEATURES,
    FEATURE_COLUMNS,
    LABEL_COLUMN,
    NUMERIC_FEATURES,
)
from src.ml.split import add_split_column, check_split_is_temporal


def _preprocessing():
    indexers = [
        StringIndexer(inputCol=c, outputCol=f"{c}_idx", handleInvalid="keep")
        for c in CATEGORICAL_FEATURES
    ]
    imputer = Imputer(
        inputCols=NUMERIC_FEATURES,
        outputCols=[f"{c}_imp" for c in NUMERIC_FEATURES],
        strategy="median",
    )
    assembler = VectorAssembler(
        inputCols=[f"{c}_idx" for c in CATEGORICAL_FEATURES]
        + [f"{c}_imp" for c in NUMERIC_FEATURES],
        outputCol="features",
    )
    return indexers + [imputer, assembler]


def build_classifier(max_bins=64):
    gbt = GBTClassifier(
        labelCol=LABEL_COLUMN, weightCol="class_weight", maxBins=max_bins,
        **GBT_PARAMS,
    )
    return Pipeline(stages=_preprocessing() + [gbt])


def build_regressor(max_bins=64):
    gbt = GBTRegressor(labelCol=REGRESSION_TARGET, maxBins=max_bins, **GBT_PARAMS)
    return Pipeline(stages=_preprocessing() + [gbt])


def add_class_weight(df):
    """Weight positives by negatives/positives of the given (train) rows."""
    counts = {r[LABEL_COLUMN]: r["n"] for r in df.groupBy(LABEL_COLUMN)
              .agg(F.count("*").alias("n")).collect()}
    ratio = counts.get(0, 0) / counts[1] if counts.get(1) else 1.0
    weight = F.when(F.col(LABEL_COLUMN) == 1, F.lit(ratio)).otherwise(F.lit(1.0))
    return df.withColumn("class_weight", weight), ratio


def prepare(df):
    """Keep declared features only, cast numerics, add the temporal split."""
    check_features(FEATURE_COLUMNS)
    keep = FEATURE_COLUMNS + [LABEL_COLUMN, REGRESSION_TARGET, "in_crs_dep_ts_utc"]
    df = df.select(*keep)
    for c in NUMERIC_FEATURES:
        df = df.withColumn(c, F.col(c).cast("double"))
    df = add_split_column(df).where(F.col("split").isNotNull())
    check_split_is_temporal(df)
    return df


def run_classifier(df):
    # Unlabelled pairs (missed is null) are excluded from training and metrics.
    df = df.where(F.col(LABEL_COLUMN).isNotNull())
    train, _ = add_class_weight(df.where("split = 'train'"))
    model = build_classifier().fit(train)
    valid = evaluate.with_positive_score(model.transform(df.where("split = 'valid'")))
    test = evaluate.with_positive_score(model.transform(df.where("split = 'test'")))
    chosen = evaluate.choose_threshold(valid, MIN_PRECISION)
    threshold = chosen[0] if chosen else 0.5
    metrics = {
        "valid_pr_auc": evaluate.pr_auc(valid),
        "test_pr_auc": evaluate.pr_auc(test),
        "threshold": threshold,
        "threshold_found": chosen is not None,
    }
    for name, value in evaluate.confusion_at(test, threshold).items():
        metrics[f"test_{name}"] = value
    for name, value in evaluate.always_negative_baseline(test).items():
        metrics[f"baseline_{name}"] = value
    return model, metrics


def run_regressor(df):
    df = df.where(F.col(REGRESSION_TARGET).isNotNull())
    train = df.where("split = 'train'")
    test = df.where("split = 'test'")
    model = build_regressor().fit(train)
    metrics = {f"test_{k}": v for k, v in
               evaluate.regression_metrics(model.transform(test), REGRESSION_TARGET).items()}
    for k, v in evaluate.mean_baseline_metrics(train, test, REGRESSION_TARGET).items():
        metrics[f"baseline_{k}"] = v
    return model, metrics


def _git_commit():
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main():
    import mlflow
    import mlflow.spark
    from pyspark.sql import SparkSession

    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="Gold feature table path")
    parser.add_argument("--format", default="parquet", choices=["parquet", "delta"])
    parser.add_argument("--driver-memory", default="4g")
    args = parser.parse_args()

    spark = (SparkSession.builder.appName("ml-train")
             .config("spark.driver.memory", args.driver_memory)
             .getOrCreate())
    start = time.time()
    df = prepare(spark.read.format(args.format).load(args.input)).cache()
    counts = {r["split"]: r["count"] for r in df.groupBy("split").count().collect()}
    print(f"rows per split: {counts}")

    mlflow.set_experiment("correspondance-manquee")
    for name, runner in (("gbt_classifier", run_classifier),
                         ("gbt_regressor", run_regressor)):
        with mlflow.start_run(run_name=name):
            model, metrics = runner(df)
            mlflow.log_params({**GBT_PARAMS, "input": args.input,
                               "git_commit": _git_commit(),
                               **{f"rows_{k}": v for k, v in counts.items()}})
            mlflow.log_metrics({k: float(v) for k, v in metrics.items()})
            mlflow.spark.log_model(model, artifact_path="model")
            print(name, metrics)
    print(f"done in {time.time() - start:.0f}s")


if __name__ == "__main__":
    main()
