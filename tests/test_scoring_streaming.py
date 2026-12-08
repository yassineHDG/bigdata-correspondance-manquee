import json
from datetime import datetime, timedelta, timezone

import pytest

pyspark = pytest.importorskip("pyspark")
from pyspark.ml.functions import array_to_vector  # noqa: E402
from pyspark.sql import functions as F, types as T  # noqa: E402

from src.common.features import MAX_METAR_AGE_MIN, compute_connection_features  # noqa: E402
from src.lakehouse.gold import FLIGHT_COLUMNS, cancellation_status, history_facts  # noqa: E402
from src.ml.scoring import score  # noqa: E402
from src.ml.scoring_streaming import (  # noqa: E402
    DECISION_TIME, SCORE_COLUMNS, departure_stream, score_departures,
)
from test_features import FLIGHTS, PAIRS, connection, flight, report, spark  # noqa: E402,F401


class FixtureModel:
    def transform(self, features):
        probability = (
            F.lit(0.3) + F.coalesce("prev_leg_arr_delay_min", F.lit(0.0)) / 1000
            + F.coalesce("origin_wx_wind_kt", F.lit(0.0)) / 1000
            + F.coalesce("route_arr_delay_mean_30d", F.lit(0.0)) / 1000
            + F.coalesce("hub_wx_wind_kt", F.lit(0.0)) / 1000
        )
        return features.withColumn("probability", array_to_vector(F.array(1 - probability, probability)))


def utc(day, hour):
    return datetime(2024, 7, day, hour, tzinfo=timezone.utc)


def fixture_frame(spark, rows, schema):
    # These fixture airports use UTC local clocks. Strip the zone only for NTZ columns.
    return spark.createDataFrame([
        tuple(value.replace(tzinfo=None) if isinstance(field.dataType, T.TimestampNTZType) else value
              for field, value in zip(schema, row, strict=True))
        for row in rows
    ], schema)


def write_event(directory, sequence, key, instant):
    timestamp = instant.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
    event = {"flight_id": key, "crs_dep_ts_utc": timestamp}
    (directory / f"{sequence}.json").write_text(json.dumps(event) + "\n", encoding="utf-8")


def test_microbatch_matches_batch_and_ignores_future_facts(spark, tmp_path):
    t = utc(10, 16)
    inbound = flight("I", "DTW", "ATL", t, utc(10, 18), prev="P",
                     origin_metar=report(t + timedelta(minutes=1)),
                     hub_metar=report(t - timedelta(minutes=91)))
    outbound = flight("O", "ATL", "LGA", utc(10, 19), utc(10, 21))
    previous = flight("P", "DTW", "ATL", utc(9, 14), utc(9, 16),
                      actual_arr=t + timedelta(minutes=5), delay=180.0)
    history = flight("H", "DTW", "ATL", utc(9, 12), utc(9, 14), actual_arr=utc(9, 14), delay=20.0)
    flights = fixture_frame(
        spark,
        [(*row, row[6], False) for row in (inbound, outbound, previous, history)],
        T.StructType([*FLIGHTS.fields, T.StructField("dep_ts_utc", T.TimestampType()),
                      T.StructField("cancelled", T.BooleanType())]),
    )
    pairs = fixture_frame(spark, [connection("I>O", inbound, outbound)], PAIRS)
    model = FixtureModel()
    features = compute_connection_features(
        pairs, flights.select(*FLIGHT_COLUMNS), history_facts(flights, cancellation_status(flights)),
        max_metar_age_min=MAX_METAR_AGE_MIN,
    )
    row = features.first()
    assert (row.prev_leg_arrived, row.prev_leg_arr_delay_min, row.origin_wx_wind_kt) == (0, None, None)
    assert (row.route_arr_delay_mean_30d, row.hub_wx_wind_kt, row.hub_wx_age_min) == (20.0, None, 91.0)
    expected = score(model, features, 2.0, 0.143).select(*SCORE_COLUMNS).collect()

    inputs = tmp_path / "events"
    inputs.mkdir()
    write_event(inputs, 0, "I", t)
    write_event(inputs, 1, "UNKNOWN", t)
    write_event(inputs, 2, "I", t + timedelta(minutes=1))
    result = []

    def collect_scores(events, _number):
        us = F.unix_micros(DECISION_TIME)
        bounds = events.agg(F.min(us).alias("low_us"), F.max(us).alias("high_us")).first()
        if bounds.low_us is not None:
            scored = score_departures(events, pairs, flights, model, 2.0, 0.143, bounds)
            if scored is not None:
                result.extend(scored.collect())

    query = (departure_stream(spark.readStream.text(str(inputs)), "5 minutes").writeStream
             .option("checkpointLocation", str(tmp_path / "checkpoint"))
             .foreachBatch(collect_scores).trigger(availableNow=True).start())
    try:
        assert query.awaitTermination(150)
    finally:
        query.stop()
    assert result == expected
    assert len(result) == 1


def test_watermark_reports_late_departures(spark, tmp_path):
    inputs = tmp_path / "events"
    inputs.mkdir()
    t = utc(10, 16)
    accepted = []

    def record(batch, _number):
        accepted.extend(row.flight_id for row in batch.collect())

    write_event(inputs, 0, "FIRST", t)
    query = (departure_stream(spark.readStream.text(str(inputs)), "5 minutes").writeStream
             .option("checkpointLocation", str(tmp_path / "checkpoint")).foreachBatch(record).start())
    try:
        query.processAllAvailable()
        write_event(inputs, 1, "LATE", t - timedelta(minutes=6))
        query.processAllAvailable()
        assert accepted == ["FIRST"]
        assert sum(operator["numRowsDroppedByWatermark"]
                   for progress in query.recentProgress for operator in progress["stateOperators"]) == 1
    finally:
        query.stop()
