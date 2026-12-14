from pathlib import Path

import pandas as pd
import pytest

from src.analytics.export_serving import daily_hub_levels_spark, daily_hub_risk, with_levels

SAMPLE = Path(__file__).resolve().parents[1] / "data/sample-gold/ml_connection_features"


def test_daily_rate_excludes_unlabelled_pairs():
    gold = pd.DataFrame({
        "in_crs_dep_ts_utc": pd.to_datetime(["2024-11-01 08:00", "2024-11-01 09:00", "2024-11-01 10:00", "2024-11-02 08:00"]),
        "hub": "ATL", "split": "test", "missed": [1.0, 0.0, None, None],
    })
    out = daily_hub_risk(gold).set_index(["day"])
    first = out.loc[pd.Timestamp("2024-11-01").date()]
    assert (first["pairs"], first["labelled_pairs"], first["missed_pairs"], first["missed_rate"]) == (3, 2, 1, 0.5)
    assert pd.isna(out.loc[pd.Timestamp("2024-11-02").date()]["missed_rate"])


@pytest.mark.skipif(not SAMPLE.exists(), reason="frozen Gold sample absent")
def test_sample_matches_the_manifest_totals():
    out = daily_hub_risk(pd.read_parquet(SAMPLE))
    assert out["pairs"].sum() == 5000
    assert out["missed_pairs"].sum() == 162


@pytest.fixture()
def spark():
    pytest.importorskip("delta")
    from src.lakehouse.bronze import spark_session

    session = spark_session("1g")
    yield session
    session.stop()


@pytest.mark.skipif(not SAMPLE.exists(), reason="frozen Gold sample absent")
def test_delta_gold_gives_the_same_aggregate_as_the_sample_path(spark, tmp_path):
    from src.analytics.export_serving import read_daily_hub_risk

    delta = tmp_path / "ml_connection_features"
    spark.read.parquet(str(SAMPLE)).write.format("delta").save(str(delta))
    expected = read_daily_hub_risk(SAMPLE).sort_values(["day", "hub", "split"], ignore_index=True)
    got = read_daily_hub_risk(delta, "1g")
    pd.testing.assert_frame_equal(got, expected)
    assert list(got.columns) == ["day", "hub", "split", "pairs", "labelled_pairs", "missed_pairs", "missed_rate"]


@pytest.mark.skipif(not SAMPLE.exists(), reason="frozen Gold sample absent")
def test_cli_loads_the_sample_and_a_cube_folder(spark, tmp_path, monkeypatch):
    import sqlite3
    import sys

    from src.analytics import export_serving
    from src.analytics.cube import write_cube

    cube = tmp_path / "cube" / "test"
    write_cube(spark.read.parquet(str(SAMPLE)), cube, ("test",))
    db = tmp_path / "serving.db"
    monkeypatch.setattr(sys, "argv", ["export_serving", "--gold", str(SAMPLE), "--cube", str(cube),
                                      "--url", f"sqlite:///{db.as_posix()}"])
    export_serving.main()
    with sqlite3.connect(db) as connection:
        assert connection.execute("select sum(pairs), sum(missed_pairs) from daily_hub_risk").fetchone() == (5000, 162)
        assert connection.execute("select count(*) from risk_cube").fetchone()[0] > 0


def test_levels_are_joined_by_day_hub_and_split_and_left_empty_elsewhere(spark_plain):
    from datetime import datetime

    daily = daily_hub_risk(pd.DataFrame({
        "in_crs_dep_ts_utc": pd.to_datetime(["2024-10-01 08:00", "2024-10-01 09:00", "2024-10-02 08:00", "2024-11-01 08:00"]),
        "hub": "ATL", "split": ["valid", "valid", "valid", "test"], "missed": [1.0, 0.0, 0.0, 1.0],
    }))
    scores = spark_plain.createDataFrame(pd.DataFrame({
        "in_crs_dep_ts_utc": [datetime(2024, 10, 1, 8), datetime(2024, 10, 1, 9), datetime(2024, 10, 2, 8)],
        "hub": "ATL", "split": "valid", "level": ["high", "low", "medium"],
    }))
    joined = with_levels(daily, daily_hub_levels_spark(scores))
    out = joined.set_index(["day", "split"])
    first = out.loc[(pd.Timestamp("2024-10-01").date(), "valid")]
    assert (first["scored_pairs"], first["high_pairs"], first["medium_pairs"], first["low_pairs"], first["high_share"]) == (2, 1, 0, 1, 0.5)
    test_day = out.loc[(pd.Timestamp("2024-11-01").date(), "test")]
    assert pd.isna(test_day["scored_pairs"]) and pd.isna(test_day["high_share"])
    assert list(joined.columns[:7]) == ["day", "hub", "split", "pairs", "labelled_pairs", "missed_pairs", "missed_rate"]


@pytest.fixture()
def spark_plain():
    pyspark_sql = pytest.importorskip("pyspark.sql")
    session = (pyspark_sql.SparkSession.builder.master("local[1]").appName("export-levels-tests")
               .config("spark.ui.enabled", "false").config("spark.sql.shuffle.partitions", "1")
               .config("spark.sql.session.timeZone", "UTC").getOrCreate())
    yield session
    session.stop()
