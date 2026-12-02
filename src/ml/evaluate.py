"""Metrics required by CDC complication 3. Accuracy is never the main one."""

from pyspark.ml.evaluation import (
    BinaryClassificationEvaluator,
    RegressionEvaluator,
)
from pyspark.ml.functions import vector_to_array
from pyspark.sql import functions as F


def with_positive_score(predictions):
    """Add a `score` column: probability of the positive class."""
    return predictions.withColumn(
        "score", vector_to_array(F.col("probability"))[1]
    )


def pr_auc(scored, label="missed"):
    evaluator = BinaryClassificationEvaluator(
        labelCol=label, rawPredictionCol="score", metricName="areaUnderPR"
    )
    return evaluator.evaluate(scored)


def confusion_at(scored, threshold, label="missed"):
    """Confusion matrix, precision, recall, F1 and accuracy at a threshold."""
    pred = (F.col("score") >= threshold).cast("int")
    row = scored.agg(
        F.sum(((pred == 1) & (F.col(label) == 1)).cast("int")).alias("tp"),
        F.sum(((pred == 1) & (F.col(label) == 0)).cast("int")).alias("fp"),
        F.sum(((pred == 0) & (F.col(label) == 1)).cast("int")).alias("fn"),
        F.sum(((pred == 0) & (F.col(label) == 0)).cast("int")).alias("tn"),
    ).first()
    tp, fp, fn, tn = (row[k] or 0 for k in ("tp", "fp", "fn", "tn"))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    total = tp + fp + fn + tn
    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "accuracy": (tp + tn) / total if total else 0.0,
    }


def always_negative_baseline(scored, label="missed"):
    """Metrics of a model that always predicts 'connection made'."""
    baseline = scored.withColumn("score", F.lit(0.0))
    metrics = confusion_at(baseline, threshold=0.5, label=label)
    metrics["positive_rate"] = scored.agg(F.avg(label)).first()[0]
    return metrics


def choose_threshold(scored, min_precision, label="missed", steps=100):
    """Highest recall with precision >= min_precision, on validation only.

    Returns None if no threshold reaches the precision target.
    """
    best = None
    for i in range(1, steps):
        threshold = i / steps
        metrics = confusion_at(scored, threshold, label)
        if metrics["tp"] == 0 or metrics["precision"] < min_precision:
            continue
        if best is None or metrics["recall"] > best[1]["recall"]:
            best = (threshold, metrics)
    return best


def regression_metrics(predictions, label):
    out = {}
    for name in ("mae", "rmse"):
        evaluator = RegressionEvaluator(
            labelCol=label, predictionCol="prediction", metricName=name
        )
        out[name] = evaluator.evaluate(predictions)
    return out


def mean_baseline_metrics(train, test, label):
    """Regression baseline: always predict the train mean delay."""
    mean = train.agg(F.avg(label)).first()[0]
    return regression_metrics(test.withColumn("prediction", F.lit(mean)), label)
