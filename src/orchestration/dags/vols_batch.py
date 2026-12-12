"""Vols CPU batch orchestration and a lightweight frozen-sample run."""
from datetime import datetime, timezone
import os

from airflow.sdk import Param, dag, get_current_context, task

from src.orchestration import pipeline


@dag(dag_id="vols_batch", schedule=None, start_date=datetime(2024, 1, 1, tzinfo=timezone.utc),
     catchup=False, max_active_runs=1, default_args={"retries": 0},
     params={"mode": Param("sample", enum=["sample", "full"]),
             "validate_parity": Param(False, type="boolean")})
def vols_batch():
    @task.branch
    def select_mode():
        return "sample_gold" if get_current_context()["params"]["mode"] == "sample" else "preflight"

    @task
    def sample_gold():
        pipeline.run_stage("sample", pipeline.data_root() / "sample-gold")

    @task
    def preflight():
        root = pipeline.prepare_run(get_current_context()["run_id"])
        pipeline.run_stage("tracking", root)
        return root

    @task
    def stage(name, root):
        return pipeline.run_stage(name, root)

    @task
    def silver_quality(root):
        from pathlib import Path

        pipeline.check_silver(Path(root))

    @task
    def model_ready(mlflow_run_id):
        pipeline.run_stage("model_ready", mlflow_run_id)

    @task.short_circuit
    def parity_requested():
        return get_current_context()["params"]["validate_parity"]

    @task
    def frozen_parity():
        import subprocess

        for key in ("VOLS_PARITY_DATA_DIR", "VOLS_PARITY_KAFKA"):
            if not os.environ.get(key):
                raise ValueError(f"Set {key} for frozen parity")
        python = os.environ.get("VOLS_PIPELINE_PYTHON", "/opt/vols-venv/bin/python")
        subprocess.run([python, "-m", "pytest", "-rs",
                        "tests/test_parity.py::test_frozen_silver_kafka_and_gold_feature_parity"],
                       cwd=pipeline.REPO, check=True)

    selected = select_mode()
    sample = sample_gold()
    root = preflight()
    bronze = stage.override(task_id="bronze")("bronze", root)
    silver = stage.override(task_id="silver")("silver", root)
    gx = silver_quality(root)
    gold = stage.override(task_id="gold")("gold", root)
    quality = stage.override(task_id="gold_quality")("gold_quality", root)
    cube = stage.override(task_id="cube")("cube", root)
    trained = stage.override(task_id="train_gbt")("train_gbt", root)
    ready = model_ready(trained)
    selected >> [sample, root]
    bronze >> silver >> gx >> gold >> quality >> cube >> trained
    ready >> parity_requested() >> frozen_parity()


vols_batch()
