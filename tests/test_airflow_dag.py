"""Checks for the batch orchestration without the full 2024 lakehouse."""
import json

import pytest

from src.orchestration import pipeline


def test_batch_commands_preserve_cpu_limits_and_frozen_model(monkeypatch, tmp_path):
    monkeypatch.setenv("VOLS_PIPELINE_PYTHON", "pipeline-python")
    monkeypatch.delenv("VOLS_TRAIN_MEMORY", raising=False)
    for stage, (module, *_) in pipeline.MODULES.items():
        command = pipeline.command(stage, tmp_path)
        assert command[:4] == ["pipeline-python", "-B", "-m", module]
        assert command[-4:] == [
            "--data-dir", str(tmp_path), "--spark-memory", "4g" if stage == "train_gbt" else "2g",
        ]
    gold = pipeline.command("gold", tmp_path)
    assert gold[gold.index("--max-metar-age-min") + 1] == "90.0"
    assert [gold[i + 1] for i, arg in enumerate(gold) if arg == "--coverage-at"] == list(pipeline.COVERAGE)
    train = pipeline.command("train_gbt", tmp_path)
    assert "--skip-test-eval" in train
    assert train[train.index("--train-fraction") + 1] == "1"
    assert "--register" not in train
    assert train[train.index("--spark-master") + 1] == "local[2]"


def test_silver_quality_accounts_for_rejections_and_rejects_invalid_join(tmp_path):
    silver = tmp_path / "silver"
    for table in ("flights", "connections"):
        (silver / table / "_delta_log").mkdir(parents=True)

    counts = {"accepted": 99, "rejected": 1, "bronze": 100}
    (silver / "report.json").write_text(json.dumps({"quality": dict.fromkeys(("flights", "metar"), counts)}))
    for table in ("flights", "metar"):
        (silver / f"gx_{table}.json").write_text(json.dumps({
            "result": {"element_count": 100, "unexpected_count": 1},
        }))

    join = silver / "gx_metar_join.json"
    join.write_text(json.dumps({"validation": {"result": {"unexpected_count": 0}}}))
    pipeline.check_silver(tmp_path)
    join.write_text(json.dumps({"validation": {"result": {"unexpected_count": 1}}}))
    with pytest.raises(ValueError, match="rejected the METAR joins"):
        pipeline.check_silver(tmp_path)


def test_full_run_fails_early_without_raw_inputs(monkeypatch, tmp_path):
    monkeypatch.setenv("VOLS_DATA_ROOT", str(tmp_path))
    with pytest.raises(FileNotFoundError, match="2024_1.zip"):
        pipeline.prepare_run("test")


def test_dag_graph():
    pytest.importorskip("airflow.sdk")
    from src.orchestration.dags.vols_batch import vols_batch

    dag = vols_batch()
    assert dag.dag_id == "vols_batch"
    assert dag.max_active_runs == 1
    assert dag.params["mode"] == "sample"
    assert dag.get_task("select_mode").downstream_task_ids == {"sample_gold", "preflight"}
    assert dag.get_task("sample_gold").downstream_task_ids == set()
    chain = ("preflight", "bronze", "silver", "silver_quality", "gold", "gold_quality",
             "cube", "train_gbt", "model_ready", "parity_requested", "frozen_parity")
    assert set(dag.task_ids) == {*chain, "select_mode", "sample_gold"}
    for previous, next_task in zip(chain, chain[1:]):
        assert previous in dag.get_task(next_task).upstream_task_ids


def test_model_ready_runs_through_the_airflow_invocation_path(monkeypatch):
    pytest.importorskip("airflow.sdk")
    from src.orchestration.dags.vols_batch import vols_batch

    calls = []
    monkeypatch.setattr(pipeline, "run_stage", lambda stage, value: calls.append((stage, value)))
    task = vols_batch().get_task("model_ready")
    task.op_args = ("mlflow-run-id",)  # what Airflow resolves from the train_gbt XCom
    # Airflow merges the context into the call kwargs, so a parameter named like a context key is rejected.
    task.execute({"run_id": "dag-run-id", "params": {}})
    assert calls == [("model_ready", "mlflow-run-id")]
