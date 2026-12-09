"""Commands and local checks used by the Airflow DAG."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess


REPO = Path(__file__).resolve().parents[2]
COVERAGE = ("2024-09-30T12:00:00Z", "2024-10-01T12:00:00Z", "2024-11-01T12:00:00Z")
MODULES = {
    "bronze": ("src.lakehouse.bronze", "--config", "config/perimeter.yaml"),
    "silver": ("src.lakehouse.silver", "--config", "config/perimeter.yaml"),
    "gold": ("src.lakehouse.gold", "--max-metar-age-min", "90.0",
             *(arg for date in COVERAGE for arg in ("--coverage-at", date))),
    "gold_quality": ("src.ml.check_gold",),
    "cube": ("src.analytics.cube", "--splits", "train"),
    "train_gbt": ("src.ml.train", "--spark-master", "local[2]", "--seed", "42", "--train-fraction", "1",
                  "--skip-test-eval"),
}


def data_root():
    return Path(os.environ.get("VOLS_DATA_ROOT", REPO / "data")).resolve()


def prepare_run(run_id):
    import yaml

    root = data_root()
    config = yaml.safe_load((REPO / "config/perimeter.yaml").read_text(encoding="utf-8"))
    year = config["year"]
    for month in range(1, 13):
        archive = root / "bts" / f"On_Time_Reporting_Carrier_On_Time_Performance_1987_present_{year}_{month}.zip"
        if not archive.is_file():
            raise FileNotFoundError(archive)
    if not (root / "metar").is_dir():
        raise FileNotFoundError(root / "metar")
    if not os.environ.get("MLFLOW_TRACKING_URI"):
        raise ValueError("Set MLFLOW_TRACKING_URI for a full run")
    run = root / "airflow" / "runs" / sha256(run_id.encode()).hexdigest()[:24]
    run.mkdir(parents=True, exist_ok=True)
    bts = run / "bts"
    if not bts.is_symlink():
        bts.symlink_to(root / "bts", target_is_directory=True)
    if bts.resolve() != root / "bts":
        raise ValueError(f"Unexpected BTS source: {bts}")
    # Bronze can download missing METAR files. Keep those writes inside this run.
    metar = run / "metar"
    metar.mkdir(exist_ok=True)
    for source in (root / "metar").rglob("*"):
        destination = metar / source.relative_to(root / "metar")
        if source.is_dir():
            destination.mkdir(parents=True, exist_ok=True)
        elif source.is_file() and not destination.exists():
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.symlink_to(source.resolve())
    print(f"Batch run directory: {run}", flush=True)
    return str(run)


def command(stage, root):
    python = os.environ.get("VOLS_PIPELINE_PYTHON", "/opt/vols-venv/bin/python")
    prefix = [python, "-B", "-m"]
    if stage in ("sample", "model_ready", "tracking"):
        return [*prefix, "src.orchestration.pipeline", stage, str(root)]
    memory = os.environ.get("VOLS_TRAIN_MEMORY", "4g") if stage == "train_gbt" else "2g"
    return [*prefix, *MODULES[stage], "--data-dir", str(root), "--spark-memory", memory]


def read_report(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_bronze(root):
    report = read_report(root / "bronze/report.json")
    for name in ("flights", "metar"):
        if report[f"bronze_{name}"] <= 0 or not (root / "bronze" / name / "_delta_log").is_dir():
            raise ValueError(f"Missing Bronze output: {name}")


def check_silver(root):
    silver = root / "silver"
    report = read_report(silver / "report.json")
    if not all((silver / table / "_delta_log").is_dir() for table in ("flights", "connections")):
        raise ValueError("Missing Silver Delta outputs")
    for name in ("flights", "metar"):
        counts = report["quality"][name]
        gx = read_report(silver / f"gx_{name}.json")["result"]
        if (gx["element_count"], gx["unexpected_count"]) != (counts["bronze"], counts["rejected"]):
            raise ValueError(f"Great Expectations counts differ: {name}")
        if counts["accepted"] <= 0 or counts["accepted"] + counts["rejected"] != counts["bronze"]:
            raise ValueError(f"Silver input accounting mismatch: {name}")
    if read_report(silver / "gx_metar_join.json")["validation"]["result"]["unexpected_count"] != 0:
        raise ValueError("Great Expectations rejected the METAR joins")


def run_stage(stage, root):
    argv = command(stage, root)
    if stage != "train_gbt":
        subprocess.run(argv, cwd=REPO, check=True)
        if stage == "bronze":
            check_bronze(Path(root))
        elif stage == "cube":
            manifest = read_report(Path(root) / "gold/cube/train/manifest.json")
            if manifest["delta_version"] is None or not manifest["rows"]:
                raise ValueError("Cube manifest has no Delta version or results")
        return None
    run_id = None
    with subprocess.Popen(argv, cwd=REPO, stdout=subprocess.PIPE, text=True, encoding="utf-8",
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"}) as process:
        for line in process.stdout:
            print(line, end="", flush=True)
            match = re.search(r'"run_id"\s*:\s*"([a-f0-9]{32})"', line)
            if match:
                run_id = match.group(1)
        if process.wait():
            raise subprocess.CalledProcessError(process.returncode, argv)
    if not run_id:
        raise ValueError("Training did not report an MLflow run ID")
    return run_id


def sample(root):
    from pyspark.sql import SparkSession, functions as F

    from src.analytics.cube import run_cube
    from src.common.schemas import GOLD_CONNECTION_FEATURES_SCHEMA, GOLD_SCHEMA_VERSION

    manifest = read_report(root / "manifest.json")
    if (manifest["schema_version"], manifest["delta_version"], manifest["rows"],
        manifest["hub"], manifest["year"], manifest["month"], manifest["limit"], manifest["order_by"]) != (
        GOLD_SCHEMA_VERSION, 3, 5000, "ATL", 2024, 11, 5000, "connection_id"
    ):
        raise ValueError("Unexpected frozen sample manifest")
    spark = (SparkSession.builder.master("local[1]").appName("Vols Gold sample")
             .config("spark.driver.memory", "1g").config("spark.sql.shuffle.partitions", "2")
             .config("spark.sql.session.timeZone", "UTC").getOrCreate())
    try:
        paths = sorted((root / "ml_connection_features").glob("*.parquet"))
        if not paths:
            raise FileNotFoundError(root / "ml_connection_features")
        gold = spark.read.parquet(*(str(path) for path in paths))
        fields = [(field.name, field.dataType) for field in GOLD_CONNECTION_FEATURES_SCHEMA]
        if [(field.name, field.dataType) for field in gold.schema] != fields:
            raise ValueError("Unexpected Gold schema")
        counts = gold.groupBy("hub", "year", "month", "split").agg(
            F.count("*"), F.count("missed"), F.sum("missed"),
            F.countDistinct("connection_id"),
        ).collect()
        if [tuple(row) for row in counts] != [("ATL", 2024, 11, "test", 5000, 5000, 162, 5000)]:
            raise ValueError("Unexpected frozen sample counts")
        cube = run_cube(gold, splits=("test",))["risk_cube"]
        hub_counts = cube.where(F.col("grain") == "hub").select("hub", "pairs", "labelled_pairs", "missed_pairs").collect()
        if [tuple(row) for row in hub_counts] != [("ATL", 5000, 5000, 162)]:
            raise ValueError("Unexpected sample cube counts")
        print(json.dumps({"mode": "sample", "rows": 5000, "labelled": 5000, "missed": 162,
                          "hub": "ATL", "split": "test", "cube": "ok"}), flush=True)
    finally:
        spark.stop()


def verify_tracking(run_id=None):
    import mlflow
    import yaml

    from src.ml.scoring import REGISTERED_MODEL

    mlflow.set_tracking_uri(os.environ["MLFLOW_TRACKING_URI"])
    client = mlflow.MlflowClient()
    reference = yaml.safe_load((REPO / "config/thresholds.yaml").read_text(encoding="utf-8"))
    registered = client.get_model_version(REGISTERED_MODEL, str(reference["model_version"]))
    registered_run = client.get_run(registered.run_id)
    params, tags = registered_run.data.params, registered_run.data.tags
    if (registered.run_id != reference["run_id"] or
            float(params.get("threshold", "nan")) != reference["threshold"] or
            tags.get("threshold_frozen") != "true"):
        raise ValueError("Registry model does not match the frozen streaming reference")
    uri = client.get_model_version_download_uri(registered.name, registered.version)
    model_files = mlflow.artifacts.list_artifacts(artifact_uri=uri)
    if not any(not item.is_dir and Path(item.path).name == "MLmodel" for item in model_files):
        raise ValueError(f"MLflow model artifacts unavailable: {uri}")
    if run_id is None:
        return

    run = client.get_run(run_id)
    if run.data.tags.get("test_evaluated") != "false":
        raise ValueError(f"MLflow training run must have test_evaluated=false: {run_id}")
    if any(metric.startswith(("test_", "baseline_")) for metric in run.data.metrics):
        raise ValueError(f"MLflow training run has unexpected test metrics: {run_id}")
    required = {"valid_pr_auc", "valid_precision", "valid_recall"}
    if not required <= run.data.metrics.keys() or run.info.status != "FINISHED":
        raise ValueError(f"Incomplete MLflow training run: {run_id}")
    if not any(item.path == "features.json" for item in client.list_artifacts(run_id)):
        raise ValueError("Training features artifact unavailable")
    print(json.dumps({"training_run_id": run_id, "gold_delta_version": run.data.params["gold_delta_version"],
                      "streaming_reference": registered.run_id}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("sample", "tracking", "model_ready"))
    parser.add_argument("value")
    args = parser.parse_args()
    if args.stage == "sample":
        sample(Path(args.value))
    else:
        verify_tracking(args.value if args.stage == "model_ready" else None)
