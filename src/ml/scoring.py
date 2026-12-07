"""Batch and streaming scoring with the same calibration and threshold.

The saved Spark pipeline holds the preprocessing and the GBT. The odds
correction (class_weight_positive) and the decision threshold are run
parameters: load_registered reads them from the MLflow run of a registered
model version, so a reloaded model gives the same probabilities and decisions
as the batch evaluation.
"""

import os

from pyspark.sql import functions as F

from src.ml import evaluate

REGISTERED_MODEL = "correspondance-manquee-gbt"
SCORING_PARAMS = ("class_weight_positive", "threshold")


def score(model, df, class_weight, threshold=None):
    """Model probability, calibrated `score` and, given a threshold, `decision` (1 = alert)."""
    scored = evaluate.with_positive_score(model.transform(df), class_weight)
    if threshold is None:
        return scored
    return scored.withColumn("decision", (F.col("score") >= F.lit(float(threshold))).cast("int"))


def load_registered(version, name=REGISTERED_MODEL):
    """Return (model, class_weight, threshold, run_id) of a registered version."""
    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    import mlflow
    import mlflow.spark

    client = mlflow.MlflowClient()
    model_version = client.get_model_version(name, str(version))
    params = client.get_run(model_version.run_id).data.params
    missing = [p for p in SCORING_PARAMS if p not in params]
    if missing:
        raise ValueError(f"run {model_version.run_id} has no {missing}: cannot score")
    model = mlflow.spark.load_model(f"models:/{name}/{version}")
    return (model, float(params["class_weight_positive"]), float(params["threshold"]),
            model_version.run_id)
