from pathlib import Path

import pandas as pd
import pytest

from src.analytics.export_serving import daily_hub_levels_spark, daily_hub_risk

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


def test_levels_table_reads_only_validation_scores(spark):
    from datetime import datetime

    scores = spark.createDataFrame([
        (datetime(2024, 10, 1, 8), "ATL", "valid", "high"), (datetime(2024, 10, 1, 9), "ATL", "valid", "low"),
        (datetime(2024, 10, 2, 8), "ATL", "valid", "medium"),
    ], "in_crs_dep_ts_utc timestamp, hub string, split string, level string")
    out = daily_hub_levels_spark(scores)
    assert list(out.columns) == ["day", "hub", "split", "scored_pairs", "high_pairs", "medium_pairs", "low_pairs", "high_share"]
    first = out.iloc[0]
    assert (first["scored_pairs"], first["high_pairs"], first["medium_pairs"], first["low_pairs"], first["high_share"]) == (2, 1, 0, 1, 0.5)
    test_rows = spark.createDataFrame([(datetime(2024, 11, 1, 8), "ATL", "test", "high")],
                                      "in_crs_dep_ts_utc timestamp, hub string, split string, level string")
    with pytest.raises(ValueError, match="outside the validation split"):
        daily_hub_levels_spark(scores.unionByName(test_rows))


def test_cli_scores_alone_never_reads_the_gold(spark, tmp_path, monkeypatch):
    import sqlite3
    import sys
    from datetime import datetime

    from src.analytics import export_serving

    scores = tmp_path / "connection_scores_valid"
    spark.createDataFrame([(datetime(2024, 10, 1, 8), "ATL", "valid", "high")],
                          "in_crs_dep_ts_utc timestamp, hub string, split string, level string"
                          ).write.format("delta").save(str(scores))

    def no_gold(*_):
        raise AssertionError("--scores must not read the Gold")

    monkeypatch.setattr(export_serving, "read_daily_hub_risk", no_gold)
    db = tmp_path / "serving.db"
    monkeypatch.setattr(sys, "argv", ["export_serving", "--scores", str(scores), "--spark-memory", "1g",
                                      "--url", f"sqlite:///{db.as_posix()}"])
    export_serving.main()
    with sqlite3.connect(db) as connection:
        tables = {row[0] for row in connection.execute("select name from sqlite_master where type = 'table'")}
        assert tables == {"daily_hub_levels"}
        assert connection.execute("select scored_pairs, high_pairs, high_share from daily_hub_levels").fetchone() == (1, 1, 1.0)


def test_cost_counts_are_loaded_only_for_the_frozen_run(tmp_path):
    import json

    from src.analytics.export_serving import read_model_cost

    good = {"tp": 10, "fp": 20, "fn": 5, "tn": 100, "threshold": 0.143, "run_id": "2030ee9f0c6c4d3d947d617a0e256c92"}
    path = tmp_path / "cost.json"
    path.write_text(json.dumps(good))
    assert read_model_cost(path).iloc[0].to_dict() == good
    for change, message in (({"run_id": "autre"}, "not the frozen run"), ({"threshold": 0.144}, "not the frozen run"),
                            ({"fp": -1}, "non-negative"), ({"fn": 1.5}, "non-negative")):
        path.write_text(json.dumps({**good, **change}))
        with pytest.raises(ValueError, match=message):
            read_model_cost(path)
    path.write_text(json.dumps({k: v for k, v in good.items() if k != "tn"}))
    with pytest.raises(ValueError, match="lacks"):
        read_model_cost(path)


def test_cli_cost_alone_loads_the_cost_table(tmp_path, monkeypatch):
    import json
    import sqlite3
    import sys

    from src.analytics import export_serving

    path = tmp_path / "cost.json"
    path.write_text(json.dumps({"tp": 1, "fp": 2, "fn": 3, "tn": 4, "threshold": 0.143,
                                "run_id": "2030ee9f0c6c4d3d947d617a0e256c92"}))
    db = tmp_path / "serving.db"
    monkeypatch.setattr(sys, "argv", ["export_serving", "--cost", str(path), "--url", f"sqlite:///{db.as_posix()}"])
    export_serving.main()
    with sqlite3.connect(db) as connection:
        assert connection.execute("select tp, fp, fn, tn, threshold from model_cost_validation").fetchall() == [(1, 2, 3, 4, 0.143)]
        assert [r[0] for r in connection.execute("select name from sqlite_master where type = 'table'")] == ["model_cost_validation"]
