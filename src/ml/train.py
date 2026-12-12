"""Train the GBT classifier (missed connection) on the Gold feature table.

Usage (see docs/conformite-cdc.md, phase 3, partie B):
    python -B -m src.ml.train --data-dir data --train-fraction 0.05
    python -B -m src.ml.train --data-dir data --register

MLflow reads its server from MLFLOW_TRACKING_URI. Without it the run goes to
sqlite:///mlflow.db, which also hosts the Model Registry.

Order of a run (CDC §6, complication 3):
1. fit on the train months only, positives weighted by negatives/positives;
2. score valid, calibrate, choose the threshold on valid only;
3. log the threshold to MLflow, then evaluate test once with it.

If no threshold reaches the precision floor on valid, the run stops before
test: another rule needs an explicit team decision. Short runs
(--train-fraction < 1) only time train and valid and never score test.
Use --skip-test-eval to train on all train rows without scoring test.
"""

import argparse
import json
import os
from pathlib import Path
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
from src.ml.scoring import REGISTERED_MODEL, score
from src.ml.split import add_split_column, check_split_is_temporal

EXPERIMENT = "correspondance-manquee"
MIN_MAX_BINS = 32
REPO_ROOT = Path(__file__).resolve().parents[2]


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


def build_classifier(max_bins):
    gbt = GBTClassifier(
        labelCol=LABEL_COLUMN, weightCol="class_weight", maxBins=max_bins,
        **GBT_PARAMS,
    )
    return Pipeline(stages=_preprocessing() + [gbt])


def build_regressor(max_bins=64):
    gbt = GBTRegressor(labelCol=REGRESSION_TARGET, maxBins=max_bins, **GBT_PARAMS)
    return Pipeline(stages=_preprocessing() + [gbt])


def max_bins_for(train):
    """maxBins large enough for every categorical feature (+1 for unseen values).

    StringIndexer marks its output as nominal, so the GBT splits it as a
    categorical feature and needs at least one bin per category.
    """
    counts = train.agg(*[F.countDistinct(c).alias(c) for c in CATEGORICAL_FEATURES]).first()
    return max(MIN_MAX_BINS, max(counts[c] for c in CATEGORICAL_FEATURES) + 1)


def add_class_weight(df):
    """Weight positives by negatives/positives of the given (train) rows."""
    counts = {r[LABEL_COLUMN]: r["n"] for r in df.groupBy(LABEL_COLUMN)
              .agg(F.count("*").alias("n")).collect()}
    ratio = counts.get(0, 0) / counts[1] if counts.get(1) else 1.0
    weight = F.when(F.col(LABEL_COLUMN) == 1, F.lit(ratio)).otherwise(F.lit(1.0))
    return df.withColumn("class_weight", weight), ratio


def sample_train(train, fraction, seed):
    """Stratified sample of the train rows, same fraction in each class."""
    if not 0 < fraction <= 1:
        raise ValueError("train fraction must be in (0, 1]")
    if fraction == 1:
        return train
    return train.sampleBy(LABEL_COLUMN, {0: fraction, 1: fraction}, seed)


def prepare(df):
    """Keep declared features only, cast numerics, keep or add the temporal split."""
    check_features(FEATURE_COLUMNS)
    if "split" not in df.columns:
        df = add_split_column(df)
    keep = FEATURE_COLUMNS + [LABEL_COLUMN, REGRESSION_TARGET, "in_crs_dep_ts_utc", "split"]
    df = df.select(*keep)
    for c in NUMERIC_FEATURES:
        df = df.withColumn(c, F.col(c).cast("double"))
    df = df.where(F.col("split").isNotNull())
    check_split_is_temporal(df)
    return df


class _NullTracker:
    """Tracker used when no MLflow run is open (tests, dry runs)."""

    def log_params(self, params):
        pass

    def log_metrics(self, metrics):
        pass

    def set_tags(self, tags):
        pass

    def log_dict(self, data, name):
        pass


class MlflowTracker:
    def __init__(self, mlflow):
        self.mlflow = mlflow

    def log_params(self, params):
        self.mlflow.log_params(params)

    def log_metrics(self, metrics):
        self.mlflow.log_metrics({k: float(v) for k, v in metrics.items() if v is not None})

    def set_tags(self, tags):
        self.mlflow.set_tags(tags)

    def log_dict(self, data, name):
        self.mlflow.log_dict(data, name)


def _prefixed(prefix, metrics):
    return {f"{prefix}_{k}": v for k, v in metrics.items()}


class ThresholdNotReached(RuntimeError):
    """No threshold of the grid reaches the precision floor on valid."""


def run_classifier(df, tracker=None, train_fraction=1.0, seed=42, min_precision=MIN_PRECISION,
                   evaluate_test=True):
    """Fit, choose the threshold on valid, log it, then evaluate test once.

    With evaluate_test=False the test split is never scored.
    """
    tracker = tracker or _NullTracker()
    # Unlabelled pairs (missed is null) are excluded from training and metrics.
    df = df.where(F.col(LABEL_COLUMN).isNotNull())
    train = sample_train(df.where("split = 'train'"), train_fraction, seed)
    train, ratio = add_class_weight(train)
    max_bins = max_bins_for(train)
    tracker.log_params({"class_weight_positive": ratio, "max_bins": max_bins,
                        "train_fraction": train_fraction, "sample_seed": seed,
                        "min_precision": min_precision})

    start = time.time()
    model = build_classifier(max_bins).fit(train)
    timings = {"fit_seconds": time.time() - start}

    start = time.time()
    valid = score(model, df.where("split = 'valid'"), ratio)
    valid = valid.select(LABEL_COLUMN, "raw_score", "score").cache()
    valid_pr_auc = evaluate.pr_auc(valid)
    chosen = evaluate.choose_threshold(valid, min_precision)
    if chosen is None:
        best = max(m["precision"] for _, m in evaluate.threshold_table(valid))
        tracker.set_tags({"threshold_found": "false", "test_evaluated": "false"})
        tracker.log_metrics({"valid_pr_auc": valid_pr_auc, "valid_best_precision": best,
                             **timings})
        valid.unpersist()
        raise ThresholdNotReached(
            f"no threshold reaches precision {min_precision} on valid (best {best:.4f}); "
            "the run stops before test, another rule needs a team decision")
    threshold, valid_at = chosen
    rule = f"max_recall_precision_ge_{min_precision}"
    table, brier, ece = evaluate.reliability(valid)
    valid_metrics = {"pr_auc": valid_pr_auc, "brier": brier, "ece": ece, **valid_at}
    valid_baseline = evaluate.always_negative_baseline(valid)
    # The threshold is frozen here: logged before any test row is scored.
    tracker.log_params({"threshold": threshold, "threshold_rule": rule})
    tracker.set_tags({"threshold_found": "true", "threshold_frozen": "true",
                      "test_evaluated": str(evaluate_test).lower()})
    tracker.log_metrics({**_prefixed("valid", valid_metrics),
                         **_prefixed("valid_baseline", valid_baseline)})
    tracker.log_dict({"bins": table, "brier": brier, "ece": ece}, "valid_reliability.json")
    valid.unpersist()
    timings["valid_seconds"] = time.time() - start
    metrics = {"class_weight_positive": ratio, "threshold": threshold, "threshold_rule": rule,
               **_prefixed("valid", valid_metrics),
               **_prefixed("valid_baseline", valid_baseline)}
    if not evaluate_test:
        tracker.log_metrics(timings)
        tracker.log_dict({"threshold": threshold, "threshold_rule": rule, "valid": valid_at},
                         "confusion_matrices.json")
        return model, {**metrics, **timings}

    start = time.time()
    test = score(model, df.where("split = 'test'"), ratio, threshold)
    test = test.select(LABEL_COLUMN, "raw_score", "score").cache()
    test_metrics = {"pr_auc": evaluate.pr_auc(test), **evaluate.confusion_at(test, threshold)}
    baseline = evaluate.always_negative_baseline(test)
    test.unpersist()
    timings["test_seconds"] = time.time() - start
    tracker.log_metrics({**_prefixed("test", test_metrics),
                         **_prefixed("baseline", baseline), **timings})
    tracker.log_dict({"threshold": threshold, "threshold_rule": rule,
                      "valid": valid_at, "test": test_metrics, "baseline": baseline},
                     "confusion_matrices.json")
    return model, {**metrics, **_prefixed("test", test_metrics),
                   **_prefixed("baseline", baseline), **timings}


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


def _git(*args):
    try:
        return subprocess.check_output(["git", *args], cwd=REPO_ROOT, text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def perimeter_params():
    """Data perimeter logged with each run (config/perimeter.yaml and Gold V1 rules)."""
    from src.common.features import MAX_METAR_AGE_MIN, MCT_MIN

    params = {"mct_min": MCT_MIN, "max_metar_age_min": MAX_METAR_AGE_MIN}
    text = (REPO_ROOT / "config" / "perimeter.yaml").read_text(encoding="utf-8")
    for line in text.splitlines():
        if ":" in line and not line.lstrip().startswith("#"):
            key, value = line.split(":", 1)
            params[f"perimeter_{key.strip()}"] = value.strip()
    return params


def spark_session(memory, master):
    from delta import configure_spark_with_delta_pip
    from pyspark.sql import SparkSession

    builder = (
        SparkSession.builder.appName("Vols ML training").master(master)
        .config("spark.driver.memory", memory)
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "96")
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        .config("spark.jars.repositories", "https://repo.maven.apache.org/maven2")
    )
    spark = configure_spark_with_delta_pip(builder).getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    return spark


def main():
    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    import mlflow
    import mlflow.spark
    from delta.tables import DeltaTable

    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--spark-memory", default="4g")
    parser.add_argument("--spark-master", default="local[*]")
    parser.add_argument("--train-fraction", type=float, default=1.0,
                        help="stratified share of train rows for a timing run; valid stays "
                             "complete and test is not scored when below 1")
    parser.add_argument("--skip-test-eval", action="store_true",
                        help="stop after validation without scoring the test split")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--register", action="store_true",
                        help=f"register the model as {REGISTERED_MODEL} in the Model Registry")
    args = parser.parse_args()
    if args.register and args.skip_test_eval:
        parser.error("--register cannot be combined with --skip-test-eval")
    if args.register and args.train_fraction != 1:
        parser.error("--register requires the full train split (--train-fraction 1)")

    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"))
    source = args.data_dir.resolve() / "gold" / "ml_connection_features"
    spark = spark_session(args.spark_memory, args.spark_master)
    start = time.time()
    try:
        version = DeltaTable.forPath(spark, str(source)).history(1).first().version
        gold = spark.read.format("delta").option("versionAsOf", version).load(str(source))
        df = prepare(gold)
        counts = {(r["split"], r["labelled"]): r["n"] for r in df.groupBy(
            "split", F.col(LABEL_COLUMN).isNotNull().alias("labelled")).count()
            .withColumnRenamed("count", "n").collect()}
        rows = {}
        for part in ("train", "valid", "test"):
            labelled = counts.get((part, True), 0)
            rows[f"rows_{part}"] = labelled + counts.get((part, False), 0)
            rows[f"rows_{part}_labelled"] = labelled
        print(json.dumps({"gold_delta_version": version, **rows}), flush=True)

        mlflow.set_experiment(EXPERIMENT)
        kind = "full" if args.train_fraction == 1 else f"short-{args.train_fraction}"
        with mlflow.start_run(run_name=f"gbt_classifier_{kind}") as run:
            commit = _git("rev-parse", "HEAD")
            mlflow.set_tags({"git_commit": commit, "run_kind": kind,
                             "git_dirty": str(bool(_git("status", "--porcelain", "--untracked-files=no")))})
            mlflow.log_params({**GBT_PARAMS, **perimeter_params(), **rows,
                               "git_commit": commit, "gold_path": str(source),
                               "gold_delta_version": version,
                               "spark_master": args.spark_master, "spark_memory": args.spark_memory})
            mlflow.log_dict({"categorical": CATEGORICAL_FEATURES, "numeric": NUMERIC_FEATURES},
                            "features.json")
            model, metrics = run_classifier(df, MlflowTracker(mlflow), args.train_fraction,
                                            args.seed, evaluate_test=args.train_fraction == 1
                                            and not args.skip_test_eval)
            mlflow.log_metric("total_seconds", time.time() - start)
            mlflow.spark.log_model(
                model, "model",
                registered_model_name=REGISTERED_MODEL if args.register else None,
            )
            print(json.dumps({"run_id": run.info.run_id, **metrics}, default=str, indent=2), flush=True)
        print(f"done in {time.time() - start:.0f} s", flush=True)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
