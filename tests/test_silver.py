"""Silver DST and point-in-time weather boundaries."""

from datetime import datetime, timezone
import json

from pyspark.sql import SparkSession, functions as F
import pytest

from src.lakehouse.silver import metar_before_t, validate_metar_join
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


@pytest.mark.parametrize("minute, expected", [(1, "prior"), (0, None)], ids=["same-hour", "previous-hour"])
def test_metar_hourly_requires_the_same_utc_hour(spark, tmp_path, minute, expected):
    flights = spark.createDataFrame(
        [("flight", "ATL", utc(10, 10, minute), "DTW", "ATL")],
        "flight_id string, dest string, crs_dep_ts_utc timestamp, origin_station string, dest_station string",
    )
    observations = spark.createDataFrame(
        [(station, at, text, "8", "10", "M", "raw")
         for station in ("DTW", "ATL")
         for at, text in ((utc(10, 9, 55), "previous"), (utc(10, 10, 0), "prior"), (utc(10, 10, 1), "at-cutoff"))],
        "station string, observed_at_utc timestamp, metar string, sknt string, vsby string, wxcodes string, source string",
    )
    joined = metar_before_t(flights, observations, ["ATL"]).cache()
    try:
        row = joined.first()
        for side in ("origin", "hub"):
            assert row[f"{side}_metar"].metar == (expected or "previous")
            hourly = row[f"{side}_hourly_metar"]
            assert (hourly.metar if hourly else None) == expected

        coverage = validate_metar_join(joined, ["ATL"], tmp_path)
        for side in ("origin", "hub"):
            assert coverage[f"missing_{side}"] == 0
            assert coverage[f"missing_hourly_{side}"] == int(expected is None)

        if expected is None:
            invalid = joined.withColumn("origin_hourly_metar", F.col("origin_metar"))
        else:
            invalid = joined.withColumn("hub_metar", F.col("hub_metar").withField("observed_at_utc", F.col("crs_dep_ts_utc")))
        with pytest.raises(RuntimeError, match="Invalid METAR matches on 1 flights"):
            validate_metar_join(invalid, ["ATL"], tmp_path)
        audit = json.loads((tmp_path / "gx_metar_join.json").read_text(encoding="utf-8"))
        assert audit["validation"]["success"] is False
    finally:
        joined.unpersist()
