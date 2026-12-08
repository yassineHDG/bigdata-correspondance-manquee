"""Compare real batch and replay outputs produced from the same frozen inputs."""

import json
import os
from datetime import timedelta
from hashlib import sha256
from pathlib import Path

from pyspark.ml.functions import array_to_vector
from pyspark.sql import SparkSession, functions as F, types as T
import pytest
import yaml

from src.common.features import HISTORY_DAYS, MAX_METAR_AGE_MIN, compute_connection_features
from src.common.schemas import CONNECTION_FEATURES_SCHEMA, GOLD_SCHEMA_VERSION
from src.ingestion.kafka_replay_producer import TOPIC, departure_events, publish, replay, utc_instant
from src.lakehouse.gold import FLIGHT_COLUMNS, PAIR_COLUMNS, cancellation_status, history_facts
from src.ml.scoring_streaming import DECISION_TIME, create_spark, departure_stream, score_departures
from test_features import FLIGHTS, PAIRS, connection, flight, report, spark  # noqa: F401
from test_scoring_streaming import fixture_frame, utc

ROOT = Path(__file__).resolve().parents[1]
FEATURE_FIELDS = CONNECTION_FEATURES_SCHEMA.fieldNames()


def assert_feature_parity(batch, streaming):
    expected = {field.name: field.dataType for field in CONNECTION_FEATURES_SCHEMA}
    for name, frame in (("batch", batch), ("streaming", streaming)):
        assert len(frame.columns) == len(expected) and {f.name: f.dataType for f in frame.schema} == expected, name
        assert frame.take(1), f"Empty {name} parity output"
        invalid = frame.groupBy("connection_id").count().where(F.col("connection_id").isNull() | (F.col("count") != 1))
        assert not invalid.take(1), f"Null or duplicate connection_id in {name}"

    compared = batch.withColumn("_batch", F.lit(True)).alias("b").join(
        streaming.withColumn("_streaming", F.lit(True)).alias("s"), "connection_id", "full"
    )
    different = F.array_compact(F.array(*(
        F.when(~F.col(f"b.{column}").eqNullSafe(F.col(f"s.{column}")), F.lit(column))
        for column in expected if column != "connection_id"
    )))
    mismatches = compared.select("connection_id", "_batch", "_streaming", different.alias("different")).where(
        F.col("_batch").isNull() | F.col("_streaming").isNull() | (F.size("different") > 0)
    ).take(10)
    assert not mismatches, f"Batch/streaming feature differences: {mismatches}"


def frozen_delta(session, root, path, fixture):
    snapshot = fixture["snapshots"][path]
    target = root / path
    version = snapshot["version"]
    # These pinned snapshots have no Delta checkpoint: require the complete JSON prefix.
    log_dir = target / "_delta_log"
    for checkpoint in log_dir.glob("*.checkpoint.*"):
        if int(checkpoint.name.split(".", 1)[0]) <= version:
            raise AssertionError(f"Unpinned Delta checkpoint: {path}/{checkpoint.name}")
    digests = snapshot["log_sha256"]
    assert len(digests) == version + 1, f"Incomplete Delta log manifest: {path}"
    for number, digest in enumerate(digests):
        log = log_dir / f"{number:020d}.json"
        assert sha256(log.read_bytes()).hexdigest() == digest, f"Unexpected Delta log: {path}/{log.name}"
    return session.read.format("delta").option("versionAsOf", version).load(str(target))


def publish_fixture(bootstrap, departures):
    from confluent_kafka import Consumer, Producer, TopicPartition

    client = Consumer({"bootstrap.servers": bootstrap, "group.id": "vols-feature-parity",
                       "enable.auto.commit": False})
    partition = TopicPartition(TOPIC, 0)
    try:
        _, first_offset = client.get_watermark_offsets(partition, timeout=10)
        producer = Producer({"bootstrap.servers": bootstrap, "enable.idempotence": True,
                             "message.timeout.ms": 10000})
        sent = replay(iter(departures), lambda key, value: publish(producer, key, value), speed=60.0)
        _, end_offset = client.get_watermark_offsets(partition, timeout=10)
    finally:
        client.close()
    assert end_offset - first_offset == sent == len(departures), "Use a dedicated broker for parity"
    return first_offset


class CaptureModelInput:
    """Capture the production scorer's input; the parity test stops before inference."""

    features = None

    def transform(self, features):
        self.features = features
        return features.withColumn("probability", array_to_vector(F.array(F.lit(0.5), F.lit(0.5))))


def replay_features(session, bootstrap, first_offset, pairs, flights, output, checkpoint, settings):
    records = (
        session.readStream.format("kafka").option("kafka.bootstrap.servers", bootstrap)
        .option("subscribe", TOPIC).option("startingOffsets", json.dumps({TOPIC: {"0": first_offset}}))
        .option("maxOffsetsPerTrigger", settings["max_offsets_per_trigger"]).load()
    )
    accepted = 0

    def capture(events, _batch_id):
        nonlocal accepted
        events.persist()
        try:
            micros = F.unix_micros(DECISION_TIME)
            bounds = events.agg(F.count("*").alias("count"), F.min(micros).alias("low_us"),
                                F.max(micros).alias("high_us")).first()
            accepted += bounds["count"]
            if bounds.low_us is not None:
                model = CaptureModelInput()
                score_departures(events, pairs, flights, model, 1.0, 0.143, bounds)
                if model.features is not None:
                    model.features.write.mode("append").parquet(str(output))
        finally:
            events.unpersist()

    query = (departure_stream(records, settings["watermark_delay"]).writeStream
             .option("checkpointLocation", str(checkpoint)).foreachBatch(capture)
             .trigger(availableNow=True).start())
    try:
        query.awaitTermination()
    finally:
        query.stop()
    return accepted


def test_frozen_silver_kafka_and_gold_feature_parity(tmp_path):
    root = os.environ.get("VOLS_PARITY_DATA_DIR")
    bootstrap = os.environ.get("VOLS_PARITY_KAFKA")
    if not root or not bootstrap:
        pytest.skip("Requires frozen Delta snapshots and a dedicated Kafka broker")
    root = Path(root).resolve()
    fixture = yaml.safe_load((ROOT / "config/parity.yaml").read_text(encoding="utf-8"))
    settings = yaml.safe_load((ROOT / "config/spark.yaml").read_text(encoding="utf-8"))["streaming"]
    start, end = map(utc_instant, (fixture["start_utc"], fixture["end_utc"]))
    assert fixture["schema_version"] == GOLD_SCHEMA_VERSION
    assert fixture["max_metar_age_min"] == MAX_METAR_AGE_MIN

    session = create_spark(settings)
    try:
        silver = frozen_delta(session, root, "silver/flights", fixture)
        pairs = frozen_delta(session, root, "silver/connections", fixture).select(*PAIR_COLUMNS)
        gold = frozen_delta(session, root, "gold/ml_connection_features", fixture)
        departures = departure_events(silver, start, end).take(fixture["departure_count"] + 1)
        assert len(departures) == fixture["departure_count"]
        digest = sha256("".join(row.payload + "\n" for row in departures).encode("utf-8")).hexdigest()
        assert digest == fixture["departure_sha256"], f"Unexpected replay payloads: {digest}"
        first_offset = publish_fixture(bootstrap, departures)

        instant = F.col(DECISION_TIME)
        window = (instant >= F.lit(start)) & (instant < F.lit(end))
        flights = silver.select(*FLIGHT_COLUMNS, "dep_ts_utc", "cancelled")
        # Retain the 30 complete civil days with one extra UTC day on either side.
        historical = flights.where(F.to_date("crs_dep_ts_local").between(
            start.date() - timedelta(days=HISTORY_DAYS + 1), end.date() + timedelta(days=1),
        ))
        batch = compute_connection_features(
            pairs.where(window), flights.select(*FLIGHT_COLUMNS),
            history_facts(historical, cancellation_status(historical)),
            max_metar_age_min=MAX_METAR_AGE_MIN,
        )
        batch.write.parquet(str(tmp_path / "batch"))
        gold.where((F.col("year") == start.year) & (F.col("month") == start.month) & window).select(
            *FEATURE_FIELDS,
        ).write.parquet(str(tmp_path / "gold"))
        accepted = replay_features(session, bootstrap, first_offset, pairs, flights,
                                   tmp_path / "streaming", tmp_path / "checkpoint", settings)
        assert accepted == fixture["departure_count"]

        batch, streaming, stored_gold = (
            session.read.parquet(str(tmp_path / name)) for name in ("batch", "streaming", "gold")
        )
        assert_feature_parity(batch, streaming)
        assert_feature_parity(stored_gold, streaming)
        assert streaming.count() == fixture["connection_count"]
        print(f"{fixture['fixture_id']}: {accepted} Kafka events, {fixture['connection_count']} rows, "
              f"{len(FEATURE_FIELDS)} columns, 0 differences (batch, streaming, Gold)")
    finally:
        session.stop()


def test_frozen_batch_and_streaming_feature_parity():
    path = os.environ.get("VOLS_PARITY_DIR")
    if not path:
        pytest.skip("Requires matching batch and streaming outputs from the frozen inputs")
    batch, streaming = (Path(path).resolve() / name for name in ("batch", "streaming"))
    manifests = [json.loads((side / "manifest.json").read_text(encoding="utf-8")) for side in (batch, streaming)]
    for key in ("fixture_id", "max_metar_age_min", "schema_version"):
        assert manifests[0][key] == manifests[1][key], key
    assert manifests[0]["schema_version"] == GOLD_SCHEMA_VERSION

    session = (SparkSession.builder.master("local[2]").config("spark.driver.memory", "2g")
               .config("spark.sql.session.timeZone", "UTC").getOrCreate())
    try:
        assert_feature_parity(*(session.read.parquet(str(side / "features")) for side in (batch, streaming)))
    finally:
        session.stop()


def test_late_facts_respect_the_decision_cutoff(spark):
    t = utc(10, 16)
    yesterday = utc(9, 12)
    inbound = flight("I", "DTW", "ATL", t, utc(10, 18),
                     origin_metar=report(t + timedelta(minutes=1)))
    outbound = flight("O", "ATL", "LGA", utc(10, 19), utc(10, 21))
    known = flight("H", "DTW", "ATL", yesterday, utc(9, 14), actual_arr=utc(9, 14), delay=10.0)
    delayed = flight("L", "DTW", "ATL", yesterday, utc(9, 14),
                     actual_arr=t + timedelta(minutes=1), delay=30.0)
    at_t = flight("B", "DTW", "ATL", yesterday, utc(9, 14), actual_arr=t, delay=90.0)
    pairs = fixture_frame(spark, [connection("I>O", inbound, outbound)], PAIRS)
    flights = fixture_frame(
        spark, [(*row, row[6], False) for row in (inbound, outbound, known, delayed, at_t)],
        T.StructType([*FLIGHTS.fields, T.StructField("dep_ts_utc", T.TimestampType()),
                      T.StructField("cancelled", T.BooleanType())]),
    )
    events = spark.createDataFrame([("I", t)], f"flight_id string, {DECISION_TIME} timestamp")
    micros = F.unix_micros(DECISION_TIME)
    bounds = events.agg(F.min(micros).alias("low_us"), F.max(micros).alias("high_us")).first()

    def online_features(snapshot):
        model = CaptureModelInput()
        score_departures(events, pairs, snapshot, model, 1.0, 0.143, bounds)
        return model.features.first()

    offline = compute_connection_features(
        pairs, flights.select(*FLIGHT_COLUMNS), history_facts(flights, cancellation_status(flights)),
        max_metar_age_min=MAX_METAR_AGE_MIN,
    ).first()
    online = online_features(flights)
    assert offline == online
    assert online.route_arr_delay_mean_30d == 10.0
    assert online.origin_wx_age_min is None and online.origin_wx_wind_kt is None

    # A different availability record changes the snapshot, not the feature formula.
    earlier_snapshot = online_features(flights.withColumn(
        "arr_ts_utc", F.when(F.col("flight_id") == "L", F.lit(utc(9, 14))).otherwise(F.col("arr_ts_utc")),
    ))
    assert earlier_snapshot.route_arr_delay_mean_30d == 20.0
