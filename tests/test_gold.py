"""The Gold split uses the UTC year of the decision instant."""

from datetime import datetime, timezone

from pyspark.sql import SparkSession

from src.lakehouse.gold import select_gold_pairs


def test_gold_selects_only_decisions_in_utc_2024(capsys):
    spark = (SparkSession.builder.master("local[1]").appName("Gold perimeter test")
             .config("spark.sql.session.timeZone", "UTC").getOrCreate())
    try:
        utc = timezone.utc
        pairs = spark.createDataFrame([
            ("2023", datetime(2023, 12, 31, 23, 59, tzinfo=utc)),
            ("start", datetime(2024, 1, 1, tzinfo=utc)),
            ("end", datetime(2024, 12, 31, 23, 59, 59, 999999, tzinfo=utc)),
            ("2025", datetime(2025, 1, 1, tzinfo=utc)),
            ("missing", None),
        ], "connection_id string, in_crs_dep_ts_utc timestamp")

        scoped, retained = select_gold_pairs(pairs)

        assert retained == 2
        assert {row.connection_id for row in scoped.collect()} == {"start", "end"}
        assert "5 Silver pairs, 2 retained, 3 excluded" in capsys.readouterr().out
    finally:
        spark.stop()
