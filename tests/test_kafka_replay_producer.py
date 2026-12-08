import json
from datetime import datetime

import pytest

from src.ingestion.kafka_replay_producer import departure_events, replay, utc_instant


@pytest.fixture(scope="module")
def spark():
    pytest.importorskip("pyspark")
    from pyspark.sql import SparkSession

    session = (
        SparkSession.builder.master("local[2]").appName("Kafka replay tests")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "2")
        .getOrCreate()
    )
    try:
        yield session
    finally:
        session.stop()


def test_departure_events_keep_only_original_schedules_in_utc_order(spark):
    first = utc_instant("2024-11-03T05:15:00Z")
    second = utc_instant("2024-11-03T06:15:00Z")
    local = datetime(2024, 11, 3, 1, 15)
    columns = (
        "flight_id string, crs_dep_ts_utc timestamp, crs_arr_ts_utc timestamp, "
        "crs_dep_ts_local timestamp_ntz, crs_arr_ts_local timestamp_ntz, "
        "reporting_airline string, origin string, dest string, tail_number string, "
        "prev_flight_id string, arr_ts_utc timestamp, cancelled boolean"
    )
    flights = spark.createDataFrame(
        [(key, departure, second, local, local, "DL", "ATL", "ORD", None, "prev", second, False)
         for key, departure in [("later", second), ("b", first), ("a", first)]],
        columns,
    )
    rows = departure_events(flights, first, utc_instant("2024-11-03T07:00:00Z")).collect()
    assert [row.flight_id for row in rows] == ["a", "b", "later"]
    assert [row.departure_us - rows[0].departure_us for row in rows] == [0, 0, 3_600_000_000]
    assert json.loads(rows[0].payload) == {
        "flight_id": "a", "carrier": "DL", "origin": "ATL", "dest": "ORD",
        "tail_number": None, "prev_flight_id": "prev",
        "crs_dep_ts_utc": "2024-11-03T05:15:00.000000Z",
        "crs_arr_ts_utc": "2024-11-03T06:15:00.000000Z",
        "crs_dep_ts_local": "2024-11-03T01:15:00.000000",
        "crs_arr_ts_local": "2024-11-03T01:15:00.000000",
    }
    assert [row.flight_id for row in departure_events(flights, first, second).collect()] == ["a", "b"]


@pytest.mark.parametrize(("speed", "deadlines"), [(1.0, [0, 8, 8, 16]), (4.0, [0, 2, 2, 4])])
def test_replay_sends_at_scaled_deadlines_without_changing_payloads(speed, deadlines):
    events = [(offset * 1_000_000, key, key.upper())
              for offset, key in [(10, "a"), (18, "b"), (18, "c"), (26, "d")]]
    now = 100.0
    sent = []

    def advance(seconds):
        nonlocal now
        now += seconds

    def send(key, payload):
        sent.append((now - 100, key, payload))
        advance(0.25)

    assert replay(iter(events), send, speed, clock=lambda: now, wait=advance) == 4
    # Tied departures are sent in order as soon as the previous send finishes.
    deadlines[2] += 0.25
    assert sent == [(deadline, key, payload) for deadline, (_, key, payload) in zip(deadlines, events)]
