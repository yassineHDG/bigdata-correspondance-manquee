"""Calibration, threshold freezing and Gold checks of the GBT training.

The rows below are hand-written or seeded-random fixtures, not project data.
"""

from datetime import datetime
import random

import pytest

pyspark = pytest.importorskip("pyspark")
from pyspark.ml.linalg import Vectors  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402

from src.common.schemas import GOLD_CONNECTION_FEATURES_SCHEMA  # noqa: E402
from src.ml import evaluate  # noqa: E402
from src.ml.check_gold import check_gold  # noqa: E402
from src.ml.feature_set import CATEGORICAL_FEATURES, LABEL_COLUMN, NUMERIC_FEATURES  # noqa: E402
from src.ml.train import build_classifier, max_bins_for, prepare, run_classifier, sample_train  # noqa: E402


@pytest.fixture(scope="module")
def spark():
    session = (SparkSession.builder.master("local[1]").appName("training tests")
               .config("spark.ui.enabled", "false")
               .config("spark.sql.shuffle.partitions", "1")
               .config("spark.sql.session.timeZone", "UTC")
               .getOrCreate())
    yield session


def _row(month, i, missed, origins=3):
    row = {c: f"v{i % 3}" for c in CATEGORICAL_FEATURES}
    row["in_origin"] = f"o{i % origins}"
    row.update({c: float(i % 7) for c in NUMERIC_FEATURES})
    row["layover_margin_min"] = 5.0 if missed else 60.0
    row["prev_leg_arr_delay_min"] = None if i % 5 == 0 else float(i)
    row[LABEL_COLUMN] = missed
    row["in_arr_delay_min"] = 40.0 if missed else 0.0
    row["in_crs_dep_ts_utc"] = datetime(2024, month, 1 + i % 27, 8)
    return row


def _toy(spark, origins=3, per_month=12):
    rows = [_row(m, i, int(i % 4 == 0), origins) for m in range(1, 13) for i in range(per_month)]
    return spark.createDataFrame(rows)


def test_calibration_divides_the_odds_by_the_class_weight(spark):
    df = spark.createDataFrame(
        [(Vectors.dense([0.5, 0.5]),), (Vectors.dense([0.1, 0.9]),)], ["probability"])
    rows = evaluate.with_positive_score(df, class_weight=3.0).collect()
    assert rows[0]["raw_score"] == pytest.approx(0.5)
    assert rows[0]["score"] == pytest.approx(0.25)  # odds 1 -> 1/3
    assert rows[1]["score"] == pytest.approx(0.9 / (0.9 + 3 * 0.1))
    same = evaluate.with_positive_score(df, class_weight=1.0).collect()
    assert [r["score"] for r in same] == pytest.approx([r["raw_score"] for r in same])
    with pytest.raises(ValueError):
        evaluate.with_positive_score(df, class_weight=0)


def test_threshold_table_matches_direct_confusion(spark):
    rng = random.Random(7)
    rows = [(rng.random(), int(rng.random() < 0.2)) for _ in range(500)]
    scored = spark.createDataFrame(rows, ["score", LABEL_COLUMN])
    table = {round(t, 4): m for t, m in evaluate.threshold_table(scored, bins=100)}
    for threshold in (0.05, 0.3, 0.5, 0.77, 0.99):
        fast = table[threshold]
        slow = evaluate.confusion_at(scored, threshold)
        assert {k: fast[k] for k in ("tp", "fp", "fn", "tn")} == {k: slow[k] for k in ("tp", "fp", "fn", "tn")}


def test_choose_threshold_maximises_recall_under_the_precision_floor(spark):
    # Recall 1 needs the 0.25 row (precision 0.5 < 0.6). Recall 0.75 is reached from
    # 0.45 to 0.65; the tie keeps the best precision, above 0.55 (3 TP, 1 FP).
    rows = [(0.95, 1), (0.85, 1), (0.75, 0), (0.65, 1), (0.55, 0), (0.45, 0), (0.35, 0), (0.25, 1)]
    scored = spark.createDataFrame(rows, ["score", LABEL_COLUMN])
    threshold, metrics = evaluate.choose_threshold(scored, 0.6, bins=100)
    assert 0.55 < threshold <= 0.65
    assert (metrics["tp"], metrics["fp"]) == (3, 1)
    assert metrics["recall"] == pytest.approx(0.75)
    assert evaluate.choose_threshold(scored, 1.01, bins=100) is None


def test_reliability_of_a_calibrated_score(spark):
    rows = [(0.25, 1)] + [(0.25, 0)] * 3 + [(0.75, 1)] * 3 + [(0.75, 0)]
    table, brier, ece = evaluate.reliability(spark.createDataFrame(rows, ["score", LABEL_COLUMN]))
    assert ece == pytest.approx(0.0)
    assert [t["rows"] for t in table] == [4, 4]
    assert brier == pytest.approx(0.1875)


class RecordingTracker:
    def __init__(self):
        self.events = []

    def log_params(self, params):
        self.events.append(("params", dict(params)))

    def log_metrics(self, metrics):
        self.events.append(("metrics", dict(metrics)))

    def set_tags(self, tags):
        self.events.append(("tags", dict(tags)))

    def log_dict(self, data, name):
        self.events.append(("dict", name))


def test_threshold_is_logged_before_any_test_metric(spark):
    tracker = RecordingTracker()
    _, metrics = run_classifier(prepare(_toy(spark)), tracker)
    frozen = next(i for i, (kind, data) in enumerate(tracker.events)
                  if kind == "params" and "threshold" in data)
    first_test = next(i for i, (kind, data) in enumerate(tracker.events)
                      if kind == "metrics" and any(k.startswith("test_") for k in data))
    assert frozen < first_test
    assert tracker.events[frozen][1]["threshold"] == metrics["threshold"]
    assert ("tags", {"threshold_frozen": "true"}) in tracker.events[frozen:first_test]
    for key in ("valid_pr_auc", "valid_precision", "valid_recall", "valid_f1", "valid_ece",
                "test_pr_auc", "test_precision", "test_recall", "test_f1", "test_tp", "test_fp",
                "test_fn", "test_tn", "baseline_accuracy", "baseline_recall", "baseline_pr_auc"):
        assert key in metrics
    assert metrics["baseline_recall"] == 0.0


def test_assembler_reads_only_allow_listed_features(spark):
    from pyspark.ml.feature import VectorAssembler

    stages = build_classifier(max_bins=64).getStages()
    assembler = next(s for s in stages if isinstance(s, VectorAssembler))
    sources = {c.rsplit("_", 1)[0] for c in assembler.getInputCols()}
    assert sources == set(CATEGORICAL_FEATURES) | set(NUMERIC_FEATURES)
    assert not sources & {"missed", "in_arr_delay_min", "split", "connection_id"}
    gbt = stages[-1]
    assert gbt.getLabelCol() == "missed" and gbt.getWeightCol() == "class_weight"


def test_max_bins_covers_every_category_and_training_runs(spark):
    df = prepare(_toy(spark, origins=40, per_month=40))
    train = df.where("split = 'train'")
    assert max_bins_for(train) == 41  # 40 origins seen in train + 1 for unseen values
    _, metrics = run_classifier(df)
    assert metrics["test_recall"] > metrics["baseline_recall"]


def test_sample_train_keeps_both_classes(spark):
    train = prepare(_toy(spark, per_month=40)).where("split = 'train'")
    sampled = sample_train(train, 0.5, seed=1)
    labels = {r[LABEL_COLUMN] for r in sampled.select(LABEL_COLUMN).distinct().collect()}
    assert labels == {0, 1} and 0 < sampled.count() < train.count()
    assert sample_train(train, 1.0, seed=1) is train
    with pytest.raises(ValueError):
        sample_train(train, 0, seed=1)


def test_prepare_keeps_the_gold_split_column(spark):
    df = _toy(spark).withColumn("split", pyspark.sql.functions.lit("train"))
    df = df.where("month(in_crs_dep_ts_utc) <= 9")
    assert {r.split for r in prepare(df).select("split").distinct().collect()} == {"train"}


def _gold(spark):
    rows = []
    for i in range(30):
        month = 1 + i % 12
        row = {}
        for field in GOLD_CONNECTION_FEATURES_SCHEMA.fields:
            row[field.name] = {"string": "X", "double": 1.0, "int": 1,
                               "timestamp": datetime(2024, month, 5, 8)}[field.dataType.simpleString()]
        row.update(month=month, year=2024, missed=None if i % 10 == 0 else i % 2,
                   split="train" if month <= 9 else "valid" if month == 10 else "test")
        rows.append(tuple(row[f.name] for f in GOLD_CONNECTION_FEATURES_SCHEMA.fields))
    return spark.createDataFrame(rows, GOLD_CONNECTION_FEATURES_SCHEMA)


def test_check_gold_accepts_the_expected_counts(spark):
    gold = _gold(spark)
    expected = {"total": 30, "train": 24, "valid": 2, "test": 4}
    report, errors = check_gold(gold, expected)
    assert errors == []
    assert report["columns"] == 36
    assert report["splits"]["train"]["labelled"] == 22  # rows 0 and 20 are unlabelled train rows


def test_check_gold_rejects_wrong_counts_and_schema(spark):
    gold = _gold(spark)
    _, errors = check_gold(gold, {"total": 31, "train": 24, "valid": 2, "test": 4})
    assert any("total rows 30" in e for e in errors)
    _, errors = check_gold(gold.withColumn("in_dep_delay_min", gold["sched_layover_min"]),
                           {"total": 30, "train": 24, "valid": 2, "test": 4})
    assert any("schema differs" in e and "in_dep_delay_min" in e for e in errors)
    bad = gold.withColumn("missed", pyspark.sql.functions.when(gold["missed"] == 1, 2)
                          .otherwise(gold["missed"]))
    _, errors = check_gold(bad, {"total": 30, "train": 24, "valid": 2, "test": 4})
    assert any("label outside" in e for e in errors)
    _, errors = check_gold(gold.drop("layover_margin_min"),
                           {"total": 30, "train": 24, "valid": 2, "test": 4})
    assert any("model features missing" in e and "layover_margin_min" in e for e in errors)
