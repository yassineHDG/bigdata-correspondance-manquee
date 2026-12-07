"""Metrics required by CDC complication 3. Accuracy is never the main one."""

from pyspark.ml.evaluation import (
    BinaryClassificationEvaluator,
    RegressionEvaluator,
)
from pyspark.ml.functions import vector_to_array
from pyspark.sql import functions as F

THRESHOLD_BINS = 1000


def with_positive_score(predictions, class_weight=1.0):
    """Add `raw_score` (model probability) and `score` (calibrated probability).

    The classifier is trained with positives weighted by `class_weight`, which
    multiplies the odds of the positive class by that weight. The calibrated
    probability divides the odds back: p = q / (q + w * (1 - q)).
    With class_weight = 1 both columns are equal.
    """
    if class_weight <= 0:
        raise ValueError("class_weight must be positive")
    raw = vector_to_array(F.col("probability"))[1]
    scored = predictions.withColumn("raw_score", raw)
    calibrated = F.col("raw_score") / (
        F.col("raw_score") + F.lit(float(class_weight)) * (F.lit(1.0) - F.col("raw_score"))
    )
    return scored.withColumn("score", calibrated)


def pr_auc(scored, label="missed"):
    evaluator = BinaryClassificationEvaluator(
        labelCol=label, rawPredictionCol="score", metricName="areaUnderPR"
    )
    return evaluator.evaluate(scored)


def _rates(tp, fp, fn, tn):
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


def confusion_at(scored, threshold, label="missed"):
    """Confusion matrix, precision, recall, F1 and accuracy at a threshold.

    A row is predicted positive when score >= threshold.
    """
    pred = (F.col("score") >= threshold).cast("int")
    row = scored.agg(
        F.sum(((pred == 1) & (F.col(label) == 1)).cast("int")).alias("tp"),
        F.sum(((pred == 1) & (F.col(label) == 0)).cast("int")).alias("fp"),
        F.sum(((pred == 0) & (F.col(label) == 1)).cast("int")).alias("fn"),
        F.sum(((pred == 0) & (F.col(label) == 0)).cast("int")).alias("tn"),
    ).first()
    return _rates(*(row[k] or 0 for k in ("tp", "fp", "fn", "tn")))


def always_negative_baseline(scored, label="missed"):
    """Metrics of a model that always predicts 'connection made'.

    Its accuracy equals the share of negatives: it looks high on imbalanced
    data while recall is zero. Its PR-AUC equals the positive rate.
    """
    baseline = scored.withColumn("score", F.lit(0.0))
    metrics = confusion_at(baseline, threshold=0.5, label=label)
    metrics["positive_rate"] = scored.agg(F.avg(label)).first()[0]
    metrics["pr_auc"] = metrics["positive_rate"]
    return metrics


def threshold_table(scored, label="missed", bins=THRESHOLD_BINS):
    """Confusion counts at every threshold k / bins, in one pass over the data.

    Scores are bucketed by floor(score * bins); score >= k / bins is the same
    as bucket >= k. Returns a list of (threshold, metrics) for k = 1..bins-1.
    """
    bucket = F.least(F.floor(F.col("score") * bins), F.lit(bins - 1)).cast("int")
    counts = {
        row["bucket"]: (row["pos"], row["neg"])
        for row in scored.groupBy(bucket.alias("bucket")).agg(
            F.sum(F.col(label)).alias("pos"),
            F.sum(1 - F.col(label)).alias("neg"),
        ).collect()
    }
    total_pos = sum(p for p, _ in counts.values())
    total_neg = sum(n for _, n in counts.values())
    table = []
    tp = fp = 0
    for k in range(bins - 1, 0, -1):
        pos, neg = counts.get(k, (0, 0))
        tp, fp = tp + pos, fp + neg
        table.append((k / bins, _rates(tp, fp, total_pos - tp, total_neg - fp)))
    table.reverse()
    return table


def choose_threshold(scored, min_precision, label="missed", bins=THRESHOLD_BINS):
    """Highest recall with precision >= min_precision, on validation only.

    Ties on recall keep the higher precision. Returns (threshold, metrics),
    or None if no threshold reaches the precision target.
    """
    best = None
    for threshold, metrics in threshold_table(scored, label, bins):
        if metrics["tp"] == 0 or metrics["precision"] < min_precision:
            continue
        key = (metrics["recall"], metrics["precision"])
        if best is None or key > (best[1]["recall"], best[1]["precision"]):
            best = (threshold, metrics)
    return best


def best_f1_threshold(scored, label="missed", bins=THRESHOLD_BINS):
    """Fallback when the precision target is out of reach: the max-F1 threshold."""
    return max(threshold_table(scored, label, bins), key=lambda item: item[1]["f1"])


def reliability(scored, label="missed", bins=10):
    """Calibration check: mean predicted vs observed rate per score decile bin.

    Returns (table, brier, ece). The ECE weighs each bin's gap by its size.
    """
    bucket = F.least(F.floor(F.col("score") * bins), F.lit(bins - 1)).cast("int")
    rows = scored.groupBy(bucket.alias("bin")).agg(
        F.count("*").alias("rows"),
        F.avg("score").alias("mean_score"),
        F.avg(F.col(label).cast("double")).alias("observed_rate"),
    ).orderBy("bin").collect()
    total = sum(r["rows"] for r in rows)
    table = [r.asDict() for r in rows]
    ece = sum(r["rows"] * abs(r["mean_score"] - r["observed_rate"]) for r in rows) / total
    brier = scored.agg(F.avg((F.col("score") - F.col(label)) ** 2)).first()[0]
    return table, brier, ece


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
