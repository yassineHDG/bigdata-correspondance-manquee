"""Silver DST and point-in-time weather boundaries."""

from datetime import datetime, timezone

from pyspark.sql import SparkSession
import pytest

from src.lakehouse.silver import metar_before_t
from src.lakehouse.silver_time import resolve_flight_times


def utc(day, hour, minute):
    return datetime(2024, 3, day, hour, minute, tzinfo=timezone.utc)


def test_flight_crosses_spring_forward():
    result = resolve_flight_times(
        "2024-03-10", "0130", "0330", 60,
        "0130", "0330", 0, 0, None,
        False, False, False, "America/New_York", "America/Detroit",
    )
    assert result == (utc(10, 6, 30), utc(10, 7, 30), utc(10, 6, 30), utc(10, 7, 30))


@pytest.fixture(scope="module")
def spark():
    session = (
        SparkSession.builder.master("local[1]").appName("Silver tests")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "2").getOrCreate()
    )
    try:
        yield session
    finally:
        session.stop()


def test_metar_join_is_strictly_before_t_for_both_endpoints(spark):
    flights = spark.createDataFrame(
        [
            ("flight", "ATL", utc(10, 10, 0), "DTW", "ATL"),
            ("no-prior", "ATL", utc(10, 8, 0), "DTW", "ATL"),
        ],
        "flight_id string, dest string, crs_dep_ts_utc timestamp, origin_station string, dest_station string",
    )
    observations = spark.createDataFrame(
        [
            ("DTW", utc(10, 9, 55), "origin-before", "8", "10", "M", "raw"),
            ("DTW", utc(10, 10, 0), "origin-equal", "9", "10", "M", "raw"),
            ("ATL", utc(10, 9, 40), "hub-before", "6", "10", "M", "raw"),
            ("ATL", utc(10, 10, 1), "hub-after", "7", "10", "M", "raw"),
        ],
        "station string, observed_at_utc timestamp, metar string, sknt string, vsby string, wxcodes string, source string",
    )
    rows = {row.flight_id: row for row in metar_before_t(flights, observations, ["ATL"]).collect()}
    assert set(rows) == {"flight", "no-prior"}
    assert rows["flight"].origin_metar.metar == "origin-before"
    assert rows["flight"].hub_metar.metar == "hub-before"
    assert rows["no-prior"].origin_metar is None
    assert rows["no-prior"].hub_metar is None