"""Cube queries on a hand-written Gold fixture (not project data)."""

from datetime import datetime
import re

import pytest

pyspark = pytest.importorskip("pyspark")
from pyspark.sql import SparkSession  # noqa: E402

from src.analytics.cube import load_queries, run_cube, write_cube  # noqa: E402

COLUMNS = ("connection_id hub in_origin out_dest in_carrier out_crs_dep_hour_local "
           "month split missed in_arr_delay_min layover_margin_min").split()
ROWS = [
    # ATL, train: 3 labelled (1 missed) + 1 unlabelled.
    ("c1", "ATL", "BOS", "MIA", "DL", 8, 1, "train", 1, 30.0, 10.0),
    ("c2", "ATL", "BOS", "MIA", "DL", 8, 1, "train", 0, 0.0, 50.0),
    ("c3", "ATL", "JFK", "LAX", "DL", 9, 2, "train", 0, 10.0, 60.0),
    ("c4", "ATL", "JFK", "LAX", "DL", 9, 2, "train", None, None, 40.0),
    # ORD, train: 2 labelled, both missed.
    ("c5", "ORD", "SEA", "DEN", "UA", 17, 3, "train", 1, 45.0, 5.0),
    ("c6", "ORD", "SEA", "DEN", "UA", 17, 3, "train", 1, 20.0, 15.0),
    # Valid and test rows must not reach the default train cube.
    ("c7", "ATL", "BOS", "MIA", "DL", 8, 10, "valid", 1, 90.0, 0.0),
    ("c8", "ORD", "SEA", "DEN", "UA", 17, 11, "test", 0, 0.0, 70.0),
]
SCHEMA = ("connection_id string, hub string, in_origin string, out_dest string, in_carrier string, "
          "out_crs_dep_hour_local int, month int, split string, missed int, "
          "in_arr_delay_min double, layover_margin_min double")


@pytest.fixture(scope="module")
def gold():
    spark = (SparkSession.builder.master("local[1]").appName("cube tests")
             .config("spark.ui.enabled", "false")
             .config("spark.sql.shuffle.partitions", "1")
             .config("spark.sql.session.timeZone", "UTC").getOrCreate())
    return spark.createDataFrame(ROWS, SCHEMA)


DIMENSIONS = ("hub", "in_origin", "out_dest", "in_carrier", "out_crs_dep_hour_local", "month")


def _rows(frame, grain):
    """Rows of one grain keyed by the values of its dimensions."""
    keys = [c for c in DIMENSIONS if c in grain.split("+")]
    return {tuple(r[c] for c in keys): r for r in frame.where(f"grain = '{grain}'").collect()}


def test_queries_file_has_named_queries():
    queries = load_queries()
    assert set(queries) == {"risk_cube", "monthly_hub"}
    assert all(q.upper().startswith("SELECT") and ";" not in q for q in queries.values())


def test_hub_measures_on_train_only(gold):
    cube = run_cube(gold)["risk_cube"]
    total = cube.where("grain = 'all'").first()
    assert (total.pairs, total.labelled_pairs, total.missed_pairs) == (6, 5, 3)
    hubs = _rows(cube, "hub")
    atl, ord_ = hubs[("ATL",)], hubs[("ORD",)]
    assert (atl.pairs, atl.labelled_pairs, atl.missed_pairs) == (4, 3, 1)
    assert atl.missed_rate == pytest.approx(1 / 3)  # unlabelled pair excluded
    assert atl.in_arr_delay_mean == pytest.approx(40 / 3)
    assert atl.in_late15_rate == pytest.approx(1 / 3)
    assert atl.layover_margin_mean == pytest.approx(40.0)
    assert ord_.missed_rate == 1.0 and ord_.in_arr_delay_p90 == 45.0


def test_routes_carrier_and_hour_grains(gold):
    cube = run_cube(gold)["risk_cube"]
    grains = {r.grain for r in cube.select("grain").distinct().collect()}
    assert grains == {"all", "hub", "in_carrier", "hub+in_carrier", "hub+in_origin",
                      "hub+out_dest", "out_crs_dep_hour_local", "hub+out_crs_dep_hour_local"}
    inbound = _rows(cube, "hub+in_origin")
    assert inbound[("ATL", "BOS")].missed_rate == 0.5
    assert inbound[("ATL", "JFK")].labelled_pairs == 1
    hours = _rows(cube, "hub+out_crs_dep_hour_local")
    assert hours[("ORD", 17)].missed_pairs == 2
    # Every grain covers all train pairs exactly once.
    for grain in grains:
        assert cube.where(f"grain = '{grain}'").agg({"pairs": "sum"}).first()[0] == 6


def test_monthly_and_split_selection(gold):
    monthly = run_cube(gold, ("train", "valid", "test"))["monthly_hub"]
    months = {r.month: r.pairs for r in monthly.where("grain = 'month'").collect()}
    assert months == {1: 2, 2: 2, 3: 2, 10: 1, 11: 1}
    with pytest.raises(ValueError):
        run_cube(gold, ("holdout",))


def test_write_cube_refuses_existing_output(gold, tmp_path):
    out = tmp_path / "cube" / "train"
    manifest = write_cube(gold, out, ("train",), delta_version=3)
    assert manifest["rows"]["monthly_hub"] == 3 + 3  # 3 train months + 3 (month, hub) pairs
    assert (out / "manifest.json").exists() and (out / "risk_cube").is_dir()
    with pytest.raises(FileExistsError):
        write_cube(gold, out, ("train",))


def test_split_filter_prunes_month_partitions(gold, tmp_path):
    # Gold has no file statistics on `split`: only the `month` predicate can skip files.
    path = str(tmp_path / "gold")
    gold.write.partitionBy("month").parquet(path)
    partitioned = gold.sparkSession.read.parquet(path)
    partitioned.sparkSession.conf.set("spark.sql.maxMetadataStringLength", "10000")
    cube = run_cube(partitioned)
    plan = partitioned.sparkSession.table("gold")._jdf.queryExecution().executedPlan().toString()
    scan = next(line for line in plan.splitlines() if "FileScan" in line)
    assert re.search(r"PartitionFilters: \[month#\d+ IN \(1,2,3,4,5,6,7,8,9\)\]", scan)
    assert cube["risk_cube"].where("grain = 'all'").first().pairs == 6
    totals = run_cube(partitioned, ("train", "valid", "test"))["risk_cube"]
    assert totals.where("grain = 'all'").first().pairs == 8
