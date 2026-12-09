"""Run recovery against isolated Compose brokers and the frozen local snapshots."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
from uuid import uuid4

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not os.environ.get("VOLS_RECOVERY_DATA_DIR"),
                               reason="requires local Silver snapshots, MLflow and Docker under WSL")

INJECT = r'''
import os
import signal
import subprocess
import sys
from src.alerting.kafka_publication import KafkaAlerts
from src.ml import scoring_streaming
from src.alerting import publish_alerts

mode, *args = sys.argv[1:]
sys.argv = [mode, *args]

def kill(marker):
    print(marker, flush=True)
    os.killpg(os.getpgrp(), signal.SIGKILL)

if mode == "score":
    original = scoring_streaming.write_batch
    def fault(*args, **kwargs):
        original(*args, **kwargs)
        kill("FAULT: scores committed before checkpoint")
    scoring_streaming.write_batch = fault
    scoring_streaming.main()
else:
    original = KafkaAlerts.publish
    def fault(self, rows):
        if mode == "offline":
            subprocess.run([os.environ["RECOVERY_DOCKER"], "stop", os.environ["RECOVERY_BROKER"]],
                           check=True, timeout=40)
            print("FAULT: broker stopped after Delta alert write", flush=True)
            return original(self, rows)
        count = original(self, rows)
        if count:
            kill("FAULT: Kafka committed before checkpoint")
        return count
    KafkaAlerts.publish = fault
    publish_alerts.main()
'''


@contextmanager
def broker(port):
    docker = shutil.which("docker.exe") or shutil.which("docker")
    assert docker, "Docker executable missing"
    project = f"vols-recovery-{uuid4().hex[:10]}"
    command = [docker, "compose", "-p", project, "--profile", "kafka"]
    env = {**os.environ, "KAFKA_HOST_PORT": str(port)}
    if docker.endswith(".exe"):
        env["WSLENV"] = ":".join(filter(None, (env.get("WSLENV"), "KAFKA_HOST_PORT/w")))
    try:
        subprocess.run([*command, "up", "-d", "--wait", "kafka"], cwd=ROOT, env=env, check=True, timeout=120)
        subprocess.run([*command, "run", "--rm", "kafka-init"], cwd=ROOT, env=env, check=True, timeout=60)
        yield f"127.0.0.1:{port}", {**env, "RECOVERY_DOCKER": docker, "RECOVERY_BROKER": f"{project}-kafka-1"}
    finally:
        subprocess.run([*command, "down", "--volumes"], cwd=ROOT, env=env, check=True, timeout=60)


def run_job(work, label, command, env, expected=0):
    log = work / f"{label}.log"
    with log.open("w", encoding="utf-8") as output:
        result = subprocess.run([sys.executable, "-B", *command], cwd=ROOT, env=env, stdout=output,
                                stderr=subprocess.STDOUT, timeout=480, start_new_session=True)
    text = log.read_text(encoding="utf-8")
    assert result.returncode == expected, f"{label}: {result.returncode}\n{text[-12000:]}"
    return text


def committed_messages(address, topic):
    from confluent_kafka import Consumer, KafkaError, OFFSET_BEGINNING, TopicPartition

    consumer = Consumer({"bootstrap.servers": address, "group.id": "vols-recovery-check",
                         "enable.auto.commit": False, "enable.partition.eof": True,
                         "isolation.level": "read_committed"})
    messages = {}
    try:
        consumer.assign([TopicPartition(topic, 0, OFFSET_BEGINNING)])
        while True:
            message = consumer.poll(20)
            assert message is not None, f"Timed out reading {topic}"
            if message.error() and message.error().code() == KafkaError._PARTITION_EOF:
                return messages
            assert not message.error(), message.error()
            key = message.key()
            assert key not in messages, f"Duplicate key in {topic}: {key!r}"
            messages[key] = message.value()
    finally:
        consumer.close()


def exercise(work, source, fixture, address, env, interrupted):
    work.mkdir()
    (work / "silver").symlink_to(source / "silver", target_is_directory=True)
    common = ["--data-dir", str(work), "--bootstrap-server", address]
    replay = run_job(work, "replay", ["-m", "src.ingestion.kafka_replay_producer", *common,
                                    "--start", fixture["start_utc"], "--end", fixture["end_utc"],
                                    "--speed", "60"], env)
    assert f"{fixture['departure_count']} departures sent to vols" in replay
    assert len(committed_messages(address, "vols")) == fixture["departure_count"]
    scoring = [*common, "--available-now"]
    score_checkpoint = work / "streaming-checkpoints/scores"
    if interrupted:
        log = run_job(work, "scores-interrupted", ["-c", INJECT, "score", *scoring], env, -signal.SIGKILL)
        assert "FAULT: scores committed before checkpoint" in log
        assert (work / "gold/connection_scores/_delta_log/00000000000000000000.json").is_file()
        assert (score_checkpoint / "offsets/0").is_file() and not (score_checkpoint / "commits/0").exists()
    run_job(work, "scores", ["-m", "src.ml.scoring_streaming", *scoring], env)
    assert (score_checkpoint / "commits/0").is_file()

    alert_checkpoint = work / "streaming-checkpoints/alerts"
    if interrupted:
        log = run_job(work, "alerts-offline", ["-c", INJECT, "offline", *common, "--available-now"], env, 1)
        assert "FAULT: broker stopped after Delta alert write" in log and "KafkaException" in log
        assert (work / "gold/connection_alerts/_delta_log/00000000000000000001.json").is_file()
        assert (alert_checkpoint / "offsets/0").is_file() and not (alert_checkpoint / "commits/0").exists()
        subprocess.run([env["RECOVERY_DOCKER"], "start", env["RECOVERY_BROKER"]],
                       check=True, timeout=40)
        assert committed_messages(address, "alertes") == {}
        log = run_job(work, "alerts-interrupted", ["-c", INJECT, "alert", *common, "--available-now"],
                      env, -signal.SIGKILL)
        assert "FAULT: Kafka committed before checkpoint" in log
        published = committed_messages(address, "alertes")
        assert len(published) == 116
        assert not (alert_checkpoint / "commits/0").exists()
        assert committed_messages(address, "alertes-publication") == dict.fromkeys(published, b"1")
        print(f"Kafka outage: 0 committed after Delta write, {len(published)} recovered before checkpoint", flush=True)
    final_log = run_job(work, "alerts", ["-m", "src.alerting.publish_alerts", *common, "--available-now"], env)
    if interrupted:
        batches = (json.loads(line) for line in final_log.splitlines() if line.startswith("{"))
        assert [batch["alerts_published"] for batch in batches if batch.get("batch_id") == 0] == [0]
    assert (alert_checkpoint / "commits/0").is_file()
    messages = committed_messages(address, "alertes")
    assert committed_messages(address, "alertes-publication") == dict.fromkeys(messages, b"1")
    return messages


def test_checkpoint_recovery_matches_uninterrupted_run(tmp_path):
    from hashlib import sha256
    from pyspark.sql import functions as F
    from src.lakehouse.bronze import spark_session

    source = Path(os.environ["VOLS_RECOVERY_DATA_DIR"]).resolve()
    fixture = yaml.safe_load((ROOT / "config/parity.yaml").read_text())
    for table in ("silver/flights", "silver/connections"):
        log_dir = source / table / "_delta_log"
        assert not (log_dir / "_last_checkpoint").exists(), f"Unexpected Delta checkpoint pointer: {table}"
        assert not any(log_dir.glob("*.checkpoint.*")), f"Unexpected Delta checkpoint file: {table}"
        logs = sorted(log_dir.glob("[0-9]*.json"))
        assert [sha256(log.read_bytes()).hexdigest() for log in logs] == fixture["snapshots"][table]["log_sha256"]
    reference, recovered = tmp_path / "reference", tmp_path / "recovered"
    for port, directory, interrupted in ((19096, reference, False), (19097, recovered, True)):
        with broker(port) as (address, env):
            messages = exercise(directory, source, fixture, address, env, interrupted)
        if interrupted:
            assert messages == expected_messages
        else:
            expected_messages = messages

    spark = spark_session("2g")
    try:
        for table, count, keys in (
            ("connection_scores", fixture["connection_count"], ("connection_id", "in_crs_dep_ts_utc", "model_version")),
            ("connection_alerts", 1041, ("alert_id",)),
        ):
            baseline, resumed = (spark.read.format("delta").load(str(root / "gold" / table))
                                 for root in (reference, recovered))
            assert baseline.count() == resumed.count() == count
            for frame in (baseline, resumed):
                assert not frame.groupBy(*keys).count().where(F.col("count") != 1).take(1)
            assert not baseline.exceptAll(resumed).take(1)
            assert not resumed.exceptAll(baseline).take(1)
            if table == "connection_alerts":
                assert {row.alert_id.encode() for row in resumed.select("alert_id").collect()} == set(messages)
            print(f"{table}: reference={count}, recovered={count}, differences=0, duplicates=0", flush=True)
        print(f"Kafka alertes: reference={len(expected_messages)}, recovered={len(messages)}, differences=0, duplicates=0")
    finally:
        spark.stop()
