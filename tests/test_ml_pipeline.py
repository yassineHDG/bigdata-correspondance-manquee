"""Mechanics of the split, the metrics and the training pipelines.

The rows below are hand-written test fixtures, not project data.
They only check that the code runs and computes what it should.
"""

from datetime import datetime

import pytest

pyspark = pytest.importorskip("pyspark")
from pyspark.sql import SparkSession  # noqa: E402

from src.ml import evaluate  # noqa: E402
from src.ml.feature_set import (  # noqa: E402
    CATEGORICAL_FEATURES,
    LABEL_COLUMN,
    NUMERIC_FEATURES,
)
from src.ml.split import add_split_column, check_split_is_temporal  # noqa: E402
from src.ml.train import add_class_weight, prepare, run_classifier, run_regressor  # noqa: E402


@pytest.fixture(scope="module")
def spark():
    session = (SparkSession.builder.master("local[1]").appName("tests")
               .config("spark.ui.enabled", "false")
               .config("spark.sql.shuffle.partitions", "1")
               .getOrCreate())
    yield session
    session.stop()


def _row(month, i, missed):
    row = {c: f"v{i % 3}" for c in CATEGORICAL_FEATURES}
    row.update({c: float(i % 7) for c in NUMERIC_FEATURES})
    # Make the margin carry the signal so the model has something to learn.
    row["layover_margin_min"] = 5.0 if missed else 60.0
    row["prev_leg_arr_delay_min"] = None if i % 5 == 0 else float(i)
    row[LABEL_COLUMN] = missed
    row["in_arr_delay_min"] = 40.0 if missed else 0.0
    row["in_crs_dep_ts_utc"] = datetime(2024, month, 1 + i % 27, 8)
    return row


def _toy(spark):
    rows = [_row(m, i, int(i % 4 == 0)) for m in range(1, 13) for i in range(12)]
    return spark.createDataFrame(rows)


def test_split_follows_months(spark):
    df = add_split_column(_toy(spark))
    parts = {}
    for r in df.selectExpr("split", "month(in_crs_dep_ts_utc) AS m").distinct().collect():
        parts.setdefault(r["split"], []).append(r["m"])
    parts = {k: sorted(v) for k, v in parts.items()}
    assert parts == {"train": list(range(1, 10)), "valid": [10], "test": [11, 12]}
    check_split_is_temporal(df)


def test_overlapping_split_is_rejected(spark):
    with pytest.raises(ValueError):
        add_split_column(_toy(spark), months={"train": [1, 2], "test": [2]})


def test_class_weight_balances_positives(spark):
    train = _toy(spark).where("month(in_crs_dep_ts_utc) <= 9")
    _, ratio = add_class_weight(train)
    assert ratio == pytest.approx(3.0)  # 1 positive for 3 negatives


def test_confusion_and_baseline(spark):
    scored = spark.createDataFrame(
        [(0.9, 1), (0.8, 0), (0.2, 1), (0.1, 0)], ["score", LABEL_COLUMN])
    m = evaluate.confusion_at(scored, 0.5)
    assert (m["tp"], m["fp"], m["fn"], m["tn"]) == (1, 1, 1, 1)
    assert m["precision"] == 0.5 and m["recall"] == 0.5
    base = evaluate.always_negative_baseline(scored)
    assert base["recall"] == 0.0 and base["accuracy"] == 0.5


def test_pipelines_train_end_to_end(spark):
    df = prepare(_toy(spark))
    _, cls = run_classifier(df)
    assert {"test_pr_auc", "threshold", "baseline_recall"} <= cls.keys()
    assert cls["test_recall"] > cls["baseline_recall"]
    _, reg = run_regressor(df)
    assert reg["test_mae"] < reg["baseline_mae"]


def test_classifier_ignores_unlabelled_pairs(spark):
    rows = [_row(m, i, int(i % 4 == 0)) for m in range(1, 13) for i in range(12)]
    # Unlabelled pairs (inbound cancelled, actual times missing) in every split.
    for m in range(1, 13):
        unlabelled = _row(m, 13, 0)
        unlabelled[LABEL_COLUMN] = None
        rows.append(unlabelled)
    df = prepare(spark.createDataFrame(rows))
    _, metrics = run_classifier(df)
    test_rows = metrics["baseline_tp"] + metrics["baseline_fp"] + metrics["baseline_fn"] + metrics["baseline_tn"]
    assert test_rows == 24  # 2 test months x 12 labelled pairs, the 2 unlabelled ones dropped
    assert metrics["baseline_positive_rate"] == pytest.approx(6 / 24)
