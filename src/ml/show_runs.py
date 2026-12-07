"""Print the MLflow runs of the training experiment and the registered versions.

Usage:
    python -B -m src.ml.show_runs            # last 5 runs
    python -B -m src.ml.show_runs --last 1

Reads MLFLOW_TRACKING_URI, default sqlite:///mlflow.db (same as src.ml.train).
The output is meant to be pasted as is in the pull request.
"""

import argparse
import json
import os

KEY_METRICS = (
    "valid_pr_auc", "valid_best_precision", "valid_precision", "valid_recall", "valid_f1",
    "valid_ece", "valid_brier",
    "test_pr_auc", "test_precision", "test_recall", "test_f1", "test_accuracy",
    "test_tp", "test_fp", "test_fn", "test_tn",
    "valid_baseline_accuracy", "valid_baseline_pr_auc",
    "baseline_pr_auc", "baseline_accuracy", "baseline_precision", "baseline_recall", "baseline_f1",
    "fit_seconds", "valid_seconds", "test_seconds", "total_seconds",
)


def main():
    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    import mlflow

    from src.ml.scoring import REGISTERED_MODEL
    from src.ml.train import EXPERIMENT

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--last", type=int, default=5)
    args = parser.parse_args()
    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"))
    client = mlflow.MlflowClient()
    experiment = client.get_experiment_by_name(EXPERIMENT)
    if experiment is None:
        raise SystemExit(f"no experiment {EXPERIMENT!r} in {mlflow.get_tracking_uri()}")
    runs = client.search_runs([experiment.experiment_id], order_by=["attributes.start_time DESC"],
                              max_results=args.last)
    for run in runs:
        print(json.dumps({
            "run_id": run.info.run_id,
            "run_name": run.info.run_name,
            "status": run.info.status,
            "tags": {k: v for k, v in run.data.tags.items() if not k.startswith("mlflow.")},
            "params": dict(sorted(run.data.params.items())),
            "metrics": {k: run.data.metrics[k] for k in KEY_METRICS if k in run.data.metrics},
        }, indent=2))
    versions = client.search_model_versions(f"name='{REGISTERED_MODEL}'")
    print(json.dumps({"registered_model": REGISTERED_MODEL, "versions": [
        {"version": v.version, "run_id": v.run_id, "status": v.status} for v in versions]}, indent=2))


if __name__ == "__main__":
    main()
