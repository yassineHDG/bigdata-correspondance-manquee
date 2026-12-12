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
from src.ml.scoring import load_registered, score  # noqa: E402
from src.ml.train import (  # noqa: E402
    MlflowTracker,
    ThresholdNotReached,
    build_classifier,
    max_bins_for,
    prepare,
    run_classifier,
    sample_train,
)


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
    tags = [data for kind, data in tracker.events[frozen:first_test] if kind == "tags"]
    assert any(t.get("threshold_frozen") == "true" and t.get("test_evaluated") == "true"
               for t in tags)
    for key in ("valid_pr_auc", "valid_precision", "valid_recall", "valid_f1", "valid_ece",
                "test_pr_auc", "test_precision", "test_recall", "test_f1", "test_tp", "test_fp",
                "test_fn", "test_tn", "baseline_accuracy", "baseline_recall", "baseline_pr_auc"):
        assert key in metrics
    assert metrics["baseline_recall"] == 0.0


def _kinds(tracker, prefix):
    return [k for kind, data in tracker.events if kind == "metrics" for k in data if k.startswith(prefix)]


def test_run_stops_before_test_when_the_precision_floor_is_unreachable(spark):
    tracker = RecordingTracker()
    with pytest.raises(ThresholdNotReached, match="precision 1.01"):
        run_classifier(prepare(_toy(spark)), tracker, min_precision=1.01)
    assert _kinds(tracker, "test_") == [] and _kinds(tracker, "baseline_") == []
    assert not any(kind == "params" and "threshold" in data for kind, data in tracker.events)
    assert ("tags", {"threshold_found": "false", "test_evaluated": "false"}) in tracker.events


def test_timing_run_never_scores_test(spark):
    tracker = RecordingTracker()
    _, metrics = run_classifier(prepare(_toy(spark, per_month=40)), tracker,
                                train_fraction=0.5, evaluate_test=False)
    assert _kinds(tracker, "test_") == [] and _kinds(tracker, "baseline_") == []
    assert not any(k.startswith(("test_", "baseline_")) for k in metrics)
    assert {"threshold", "valid_pr_auc", "valid_recall", "fit_seconds", "valid_seconds"} <= set(metrics)
    assert any(kind == "tags" and data.get("test_evaluated") == "false"
               for kind, data in tracker.events)



def test_full_dag_training_skips_test_and_passes_model_ready(spark, tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace
    from unittest.mock import Mock

    from delta.tables import DeltaTable
    import mlflow
    import mlflow.spark
    import yaml

    from src.ml import train
    from src.orchestration import pipeline

    data = _toy(spark, per_month=18)
    read = Mock()
    read.format.return_value.option.return_value.load.return_value = data
    monkeypatch.setattr(train, "spark_session", lambda *_: SimpleNamespace(read=read, stop=lambda: None))
    delta = Mock()
    delta.history.return_value.first.return_value.version = 3
    monkeypatch.setattr(DeltaTable, "forPath", Mock(return_value=delta))
    log_model = Mock()
    monkeypatch.setattr(mlflow.spark, "log_model", log_model)
    monkeypatch.setattr(train, "_git", lambda *_: "")
    monkeypatch.setattr(sys, "argv", ["train", "--data-dir", str(tmp_path),
                                      "--train-fraction", "1", "--skip-test-eval"])

    score_splits = []
    score_rows = train.score

    def score_validation(model, frame, ratio, threshold=None):
        splits = {row.split for row in frame.select("split").distinct().collect()}
        assert splits == {"valid"}
        score_splits.append(splits)
        return score_rows(model, frame, ratio, threshold)

    monkeypatch.setattr(train, "score", score_validation)
    uri = f"sqlite:///{tmp_path}/mlflow.db"
    monkeypatch.setenv("MLFLOW_TRACKING_URI", uri)
    original_uri = mlflow.get_tracking_uri()
    mlflow.set_tracking_uri(uri)
    try:
        client = mlflow.MlflowClient()
        experiment = client.create_experiment(train.EXPERIMENT, artifact_location=(tmp_path / "artifacts").as_uri())
        with mlflow.start_run(experiment_id=experiment) as frozen:
            mlflow.log_param("threshold", 0.143)
            mlflow.set_tag("threshold_frozen", "true")
            mlflow.log_text("registered model fixture", "model/MLmodel")
        frozen_id = frozen.info.run_id
        name = train.REGISTERED_MODEL
        client.create_registered_model(name)
        client.create_model_version(name, f"runs:/{frozen_id}/model", frozen_id)
        (tmp_path / "config").mkdir()
        (tmp_path / "config/thresholds.yaml").write_text(yaml.safe_dump({
            "model_version": 1, "run_id": frozen_id, "threshold": 0.143,
        }), encoding="utf-8")

        train.main()

        trained, = [run for run in client.search_runs([experiment]) if run.info.run_id != frozen_id]
        assert score_splits == [{"valid"}]
        assert float(trained.data.params["train_fraction"]) == 1.0
        assert trained.data.tags["test_evaluated"] == "false"
        assert {"valid_pr_auc", "valid_precision", "valid_recall"} <= trained.data.metrics.keys()
        assert not any(metric.startswith("test_") for metric in trained.data.metrics)
        assert log_model.call_args.kwargs["registered_model_name"] is None

        monkeypatch.setattr(pipeline, "REPO", tmp_path)
        pipeline.verify_tracking(trained.info.run_id)
        client.set_tag(trained.info.run_id, "test_evaluated", "true")
        with pytest.raises(ValueError, match="test_evaluated=false"):
            pipeline.verify_tracking(trained.info.run_id)
        client.set_tag(trained.info.run_id, "test_evaluated", "false")
        client.log_metric(trained.info.run_id, "test_pr_auc", 0.5)
        with pytest.raises(ValueError, match="unexpected test metrics"):
            pipeline.verify_tracking(trained.info.run_id)
    finally:
        mlflow.set_tracking_uri(original_uri)


def test_registry_reload_reproduces_batch_scores_and_decisions(spark, tmp_path, monkeypatch):
    monkeypatch.setenv("MLFLOW_DISABLE_AGENT_HINT", "1")
    import mlflow
    import mlflow.spark

    monkeypatch.setenv("MLFLOW_TRACKING_URI", f"sqlite:///{tmp_path}/mlflow.db")
    mlflow.set_tracking_uri(f"sqlite:///{tmp_path}/mlflow.db")
    try:
        experiment = mlflow.create_experiment("reload-test", artifact_location=str(tmp_path / "artifacts"))
        df = prepare(_toy(spark, origins=10, per_month=40))
        with mlflow.start_run(experiment_id=experiment):
            model, metrics = run_classifier(df, MlflowTracker(mlflow))
            mlflow.spark.log_model(model, "model", registered_model_name="correspondance-manquee-gbt")
        loaded, weight, threshold, _ = load_registered(1)
    finally:
        mlflow.set_tracking_uri(None)
    assert weight == pytest.approx(metrics["class_weight_positive"])
    assert threshold == pytest.approx(metrics["threshold"])
    rows = df.where("split = 'test' and missed is not null")
    batch = score(model, rows, metrics["class_weight_positive"], metrics["threshold"])
    reloaded = score(loaded, rows, weight, threshold)
    pick = ["raw_score", "score", "decision"]
    expected = sorted(tuple(r) for r in batch.select(pick).collect())
    got = sorted(tuple(r) for r in reloaded.select(pick).collect())
    assert len(got) == len(expected) > 0
    for (eraw, escore, edec), (graw, gscore, gdec) in zip(expected, got):
        assert graw == pytest.approx(eraw) and gscore == pytest.approx(escore) and gdec == edec
    assert {d for _, _, d in got} == {0, 1}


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


def test_check_gold_rejects_null_instants_and_wrong_split_months(spark):
    F = pyspark.sql.functions
    gold = _gold(spark)
    counts = {"total": 30, "train": 24, "valid": 2, "test": 4}
    null_t = gold.withColumn("in_crs_dep_ts_utc", F.when(F.col("month") == 3, None)
                             .otherwise(F.col("in_crs_dep_ts_utc")))
    _, errors = check_gold(null_t, counts)
    assert any("null decision instant" in e for e in errors)
    # A September row tagged valid: same counts per split, wrong UTC month.
    moved = gold.withColumn("split", F.when(F.col("month") == 9, "valid").otherwise(F.col("split")))
    _, errors = check_gold(moved, {"total": 30, "train": 22, "valid": 4, "test": 4})
    assert any("valid has UTC months [9, 10]" in e for e in errors)
    shifted = gold.withColumn("month", F.when(F.col("month") == 1, 2).otherwise(F.col("month")))
    _, errors = check_gold(shifted, counts)
    assert any("partition" in e for e in errors)


@pytest.mark.parametrize("column", ["year", "month"])
def test_check_gold_rejects_a_null_partition_value(spark, column):
    # Regression: `null != x` is null in Spark, so a null partition was not counted.
    F = pyspark.sql.functions
    gold = _gold(spark)
    # Valid January 2024 instants T whose year or month partition is null.
    january = F.month("in_crs_dep_ts_utc") == 1
    nulled = gold.withColumn(column, F.when(january, F.lit(None).cast("int")).otherwise(F.col(column)))
    assert nulled.where(F.col(column).isNull()).count() == 3
    _, errors = check_gold(nulled, {"total": 30, "train": 24, "valid": 2, "test": 4})
    assert any("partition" in e for e in errors), errors
