import re
from datetime import datetime

import pandas as pd
import pytest

pyspark = pytest.importorskip("pyspark")
pytest.importorskip("delta")
from pyspark.sql import functions as F  # noqa: E402

from src.ml.feature_set import FEATURE_COLUMNS, LABEL_COLUMN, NUMERIC_FEATURES  # noqa: E402
from src.ml.levels import LEVELS, level_column, load_levels  # noqa: E402
from src.ml.scoring_batch import (  # noqa: E402
    OUTPUT_COLUMNS, SCORE_TABLE, check_output, summarise, validation_rows, with_decision_columns,
)

CONFIG = {"model_version": 1, "run_id": "run-x", "threshold": 0.143}
TS = "in_crs_dep_ts_utc"


@pytest.fixture(scope="module")
def spark():
    from src.lakehouse.bronze import spark_session

    session = spark_session("1g")
    yield session
    session.stop()


def nan_to_null(frame):
    """pandas stores a missing label as NaN: Spark needs a real null."""
    return frame.withColumn(LABEL_COLUMN, F.when(F.isnan(LABEL_COLUMN), None).otherwise(F.col(LABEL_COLUMN)))


def gold_frame(spark, rows):
    """Gold-like rows (connection_id, decision timestamp, missed) with year/month partition columns
    and every declared feature set to 1 or 'x'."""
    records = []
    for connection_id, moment, missed in rows:
        record = {"connection_id": connection_id, "hub": "ATL", TS: moment, LABEL_COLUMN: missed,
                  "year": moment.year, "month": moment.month}
        record.update({c: 1 for c in NUMERIC_FEATURES})
        record.update({c: "x" for c in FEATURE_COLUMNS if c not in NUMERIC_FEATURES and c != "hub"})
        records.append(record)
    frame = pd.DataFrame(records)
    frame[LABEL_COLUMN] = frame[LABEL_COLUMN].astype("float64")
    return nan_to_null(spark.createDataFrame(frame))


ROWS = [
    ("sep", datetime(2024, 9, 30, 23, 59), 0.0),
    ("oct_first", datetime(2024, 10, 1, 0, 0), 1.0),
    ("oct_unlabelled", datetime(2024, 10, 31, 23, 59), None),
    ("nov", datetime(2024, 11, 1, 0, 0), 1.0),
    ("dec", datetime(2024, 12, 15, 8, 0), 0.0),
]


def test_only_the_validation_month_is_kept_and_test_months_are_dropped(spark):
    rows = validation_rows(gold_frame(spark, ROWS + [("oct_2023", datetime(2023, 10, 5, 8, 0), 0.0)]))
    collected = rows.collect()
    assert sorted(r["connection_id"] for r in collected) == ["oct_first", "oct_unlabelled"]
    assert {r["split"] for r in collected} == {"valid"}
    assert sum(r[LABEL_COLUMN] is None for r in collected) == 1
    assert all(isinstance(r[c], float) for r in collected for c in NUMERIC_FEATURES)


def test_a_row_filed_under_the_wrong_partition_is_dropped(spark):
    frame = gold_frame(spark, [("nov_in_oct_partition", datetime(2024, 11, 2, 8, 0), 1.0)])
    frame = frame.withColumn("month", F.lit(10))
    assert validation_rows(frame).count() == 0


def test_test_partitions_are_pruned_and_never_opened(spark, tmp_path):
    gold = tmp_path / "ml_connection_features"
    gold_frame(spark, ROWS).write.format("delta").partitionBy("year", "month", "hub").save(str(gold))
    # Overwrite every November and December data file with bytes that are not Parquet:
    # any read that opens them fails, so a passing scan proves they were never opened.
    corrupted = [f for m in (11, 12) for f in (gold / "year=2024" / f"month={m}").rglob("*.parquet")]
    assert corrupted
    for data_file in corrupted:
        data_file.write_bytes(b"not a parquet file")
    frame = spark.read.format("delta").load(str(gold))
    with pytest.raises(Exception):
        frame.where(F.month(TS) == 10).count()  # a timestamp filter alone opens the test files

    rows = validation_rows(frame)
    assert sorted(r["connection_id"] for r in rows.collect()) == ["oct_first", "oct_unlabelled"]
    plan = rows._jdf.queryExecution().executedPlan().toString()
    partition_filters = re.search(r"PartitionFilters: \[([^\]]*)\]", plan)
    assert partition_filters and "year" in partition_filters.group(1) and "month" in partition_filters.group(1)


def test_levels_follow_the_bounds_and_the_high_bound_is_the_alert_threshold(spark):
    high, medium = load_levels()
    assert (high, medium) == (0.143, 0.07)
    frame = spark.createDataFrame([(v,) for v in [0.0, 0.0699, 0.07, 0.1429, 0.143, 0.9, None]], "score double")
    got = [r["level"] for r in frame.withColumn("level", level_column(high, medium)).collect()]
    assert got == ["low", "low", "medium", "medium", "high", "high", None]
    assert set(got) - {None} <= set(LEVELS)


def test_levels_refuse_a_high_bound_that_differs_from_the_threshold(tmp_path):
    levels, thresholds = tmp_path / "levels.yaml", tmp_path / "thresholds.yaml"
    thresholds.write_text("model_version: 1\nrun_id: r\nthreshold: 0.143\n")
    levels.write_text("high: 0.15\nmedium: 0.07\n")
    with pytest.raises(ValueError, match="frozen threshold"):
        load_levels(levels, thresholds)
    levels.write_text("high: 0.143\nmedium: 0.2\n")
    with pytest.raises(ValueError, match="0 < medium < high"):
        load_levels(levels, thresholds)


def scored_frame(spark):
    rows = [(0.5, 1.0), (0.2, 0.0), (0.143, 1.0), (0.1, 1.0), (0.08, 0.0), (0.07, None), (0.01, 0.0), (0.02, 1.0), (0.0, 0.0)]
    base = spark.createDataFrame(rows, f"score double, {LABEL_COLUMN} double")
    base = base.withColumn("decision", (F.col("score") >= 0.143).cast("int"))
    return with_decision_columns(base, CONFIG, 0.143, 0.07)


def test_decision_columns_carry_the_provenance_and_match_the_level(spark):
    out = scored_frame(spark)
    row = out.first()
    assert (row["model_version"], row["run_id"], row["threshold"]) == (1, "run-x", 0.143)
    assert out.where((F.col("decision") == 1) != (F.col("level") == "high")).count() == 0


def test_summary_counts_levels_and_precision_recall_at_the_threshold(spark):
    got = summarise(scored_frame(spark))
    assert got["pairs"] == 9
    assert {k: v["pairs"] for k, v in got["levels"].items()} == {"high": 3, "medium": 3, "low": 3}
    assert got["levels"]["high"] == {"pairs": 3, "share": 3 / 9, "labelled": 3, "missed": 2, "missed_rate": 2 / 3}
    assert got["levels"]["medium"]["labelled"] == 2 and got["levels"]["medium"]["missed"] == 1
    assert got["levels"]["low"]["missed"] == 1
    assert got["at_threshold"] == {"tp": 2, "fp": 1, "fn": 2, "precision": 2 / 3, "recall": 0.5}


def test_the_output_has_no_label_column():
    assert LABEL_COLUMN not in OUTPUT_COLUMNS
    assert "in_arr_delay_min" not in OUTPUT_COLUMNS


@pytest.mark.parametrize("name", ["connection_scores", "connection_alerts", "ml_connection_features", "other"])
def test_only_the_dedicated_table_can_be_written(tmp_path, name):
    with pytest.raises(SystemExit, match=SCORE_TABLE):
        check_output(tmp_path / name, overwrite=True)


def test_the_dedicated_table_is_replaced_only_with_overwrite(tmp_path):
    output = tmp_path / SCORE_TABLE
    check_output(output, overwrite=False)
    output.mkdir()
    with pytest.raises(SystemExit, match="--overwrite"):
        check_output(output, overwrite=False)
    check_output(output, overwrite=True)
