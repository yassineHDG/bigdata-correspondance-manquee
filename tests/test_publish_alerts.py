from contextlib import closing
from datetime import datetime, timezone
import json
import os
import sqlite3

import pytest

pytest.importorskip("pyspark")
pytest.importorskip("delta")
pytest.importorskip("confluent_kafka")
from confluent_kafka import Consumer, KafkaError, OFFSET_BEGINNING, TopicPartition  # noqa: E402

from src.alerting.kafka_publication import ALERT_TOPIC, KafkaAlerts  # noqa: E402
from src.alerting.publish_alerts import ALERT_FIELDS, alerts_from_scores, open_alerts_table, publish_batch  # noqa: E402
from src.lakehouse.bronze import spark_session  # noqa: E402

REFERENCE = {"threshold": 0.143, "model_version": 1, "run_id": "test-mlflow-run"}


@pytest.fixture
def scores(spark):
    decision_time = datetime(2024, 7, 1, 12, tzinfo=timezone.utc)
    columns = ("connection_id string, hub string, in_crs_dep_ts_utc timestamp, score double, "
               "threshold double, run_id string, model_version int, decision int")
    return spark.createDataFrame([
        (key, "ATL", decision_time, value, REFERENCE["threshold"], REFERENCE["run_id"], 1, decision)
        for key, value, decision in (("below", 0.142999, 0), ("equal", 0.143, 1), ("above", 0.2, 1))
    ], columns)


@pytest.fixture(scope="module")
def spark():
    session = spark_session("2g")
    try:
        yield session
    finally:
        session.stop()


def test_threshold_and_stable_alert_ids(scores):
    first = {row.connection_id: row for row in alerts_from_scores(scores, REFERENCE).collect()}
    second = {row.connection_id: row for row in alerts_from_scores(scores.unionByName(scores), REFERENCE).collect()}
    assert set(first) == {"equal", "above"}
    assert first == second
    assert first["equal"].alert_id != first["above"].alert_id


@pytest.mark.skipif(not os.environ.get("VOLS_TEST_KAFKA"), reason="requires an empty isolated Kafka broker")
def test_gold_and_kafka_replay_publish_only_once(spark, scores, tmp_path):
    bootstrap = os.environ["VOLS_TEST_KAFKA"]
    gold = open_alerts_table(spark, tmp_path / "alerts")

    with closing(sqlite3.connect(tmp_path / "first.db")) as index:
        first = KafkaAlerts(bootstrap, index)
        assert publish_batch(scores.unionByName(scores), gold, first, REFERENCE) == 2
    # Rebuild the local index from Kafka, as a new process would on a score replay.
    with closing(sqlite3.connect(tmp_path / "second.db")) as index:
        restarted = KafkaAlerts(bootstrap, index)
        assert publish_batch(scores, gold, restarted, REFERENCE) == 0

    consumer = Consumer({
        "bootstrap.servers": bootstrap, "group.id": "vols-alert-test",
        "isolation.level": "read_committed", "enable.auto.commit": False,
        "enable.partition.eof": True,
    })
    committed = []
    try:
        consumer.assign([TopicPartition(ALERT_TOPIC, 0, OFFSET_BEGINNING)])
        while True:
            message = consumer.poll(15)
            assert message is not None
            if message.error() and message.error().code() == KafkaError._PARTITION_EOF:
                break
            assert message.error() is None
            payload = json.loads(message.value())
            assert set(payload) == set(ALERT_FIELDS)
            assert message.key().decode() == payload["alert_id"]
            assert payload["in_crs_dep_ts_utc"] == "2024-07-01T12:00:00.000000Z"
            committed.append(payload)
    finally:
        consumer.close()
    rows = gold.toDF().select("alert_id", "connection_id").collect()
    assert len(rows) == len(committed) == 2
    assert {(row.alert_id, row.connection_id) for row in rows} == {
        (payload["alert_id"], payload["connection_id"]) for payload in committed
    }
