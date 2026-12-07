"""Check the Gold feature table before any training run.

Usage:
    python -B -m src.ml.check_gold --data-dir data

Stops with an error if the schema, the row count or the split counts differ
from the expected values (Gold V1, main @ 5eaa505, issue #30), if a decision
instant T is null, if a split holds other UTC months than SPLIT_MONTHS or T
falls outside the 2024 perimeter, if the year/month partitions differ from
the UTC year/month of T, if the label
`missed` holds anything but 0, 1 or null, or if a model feature is missing
from Gold or is not on the allow list of docs/features-autorisees.md.
"""

import argparse
import json
from pathlib import Path
import sys

from pyspark.sql import functions as F

from src.common.schemas import GOLD_CONNECTION_FEATURES_SCHEMA
from src.ml.config import DECISION_TS_COLUMN, SPLIT_MONTHS
from src.ml.feature_policy import check_features
from src.ml.feature_set import FEATURE_COLUMNS, LABEL_COLUMN
from src.ml.split import check_split_is_temporal

EXPECTED_YEAR = 2024
EXPECTED_ROWS = {
    "total": 91_714_847,
    "train": 68_527_089,
    "valid": 8_464_164,
    "test": 14_723_594,
}


def check_months(gold, months=SPLIT_MONTHS, year=EXPECTED_YEAR, ts_column=DECISION_TS_COLUMN):
    """Errors on null T, on UTC months outside each split, and on partition mismatch.

    Months and years are read in the session time zone, which must be UTC.
    """
    errors = []
    zone = gold.sparkSession.conf.get("spark.sql.session.timeZone")
    if zone not in ("UTC", "Etc/UTC", "GMT", "Z"):
        return [f"Spark session time zone is {zone}, expected UTC"]
    ts = F.col(ts_column)
    nulls = gold.where(ts.isNull()).count()
    if nulls:
        errors.append(f"{nulls} rows have a null decision instant {ts_column}")
    rows = gold.where(ts.isNotNull()).groupBy("split", F.year(ts).alias("y"), F.month(ts).alias("m")).agg(
        F.count("*").alias("n"),
        # eqNullSafe: a null year or month partition is a mismatch, not unknown.
        F.count(F.when(~F.col("year").eqNullSafe(F.year(ts))
                       | ~F.col("month").eqNullSafe(F.month(ts)), 1)).alias("bad"),
    ).collect()
    seen = {}
    for row in rows:
        seen.setdefault(row["split"], set()).add(row["m"])
        if row["y"] != year:
            errors.append(f"{row['n']} {row['split']} rows have T in {row['y']}, expected {year}")
        if row["bad"]:
            errors.append(f"{row['bad']} {row['split']} rows sit in a year/month partition "
                          f"that differs from the UTC year/month of T")
    for part, expected_months in months.items():
        got = sorted(seen.get(part, set()))
        if got != sorted(expected_months):
            errors.append(f"{part} has UTC months {got}, expected {sorted(expected_months)}")
    return errors


def check_gold(gold, expected=EXPECTED_ROWS):
    """Return (report, errors). The report also gives labelled and positive counts."""
    errors = []
    expected_schema = [(f.name, f.dataType.simpleString()) for f in GOLD_CONNECTION_FEATURES_SCHEMA]
    actual_schema = [(f.name, f.dataType.simpleString()) for f in gold.schema]
    if sorted(actual_schema) != sorted(expected_schema):
        errors.append(f"schema differs: missing {sorted(set(expected_schema) - set(actual_schema))}, "
                      f"extra {sorted(set(actual_schema) - set(expected_schema))}")
    try:
        check_features(FEATURE_COLUMNS)
    except ValueError as error:
        errors.append(f"feature policy: {error}")
    missing = sorted(set(FEATURE_COLUMNS) - set(gold.columns))
    if missing:
        errors.append(f"model features missing from Gold: {missing}")
    if LABEL_COLUMN in FEATURE_COLUMNS:
        errors.append(f"label {LABEL_COLUMN!r} is listed as a feature")
    report = {"columns": len(gold.columns), "features": len(FEATURE_COLUMNS), "splits": {}}
    bad_labels = gold.where(F.col(LABEL_COLUMN).isNotNull() & ~F.col(LABEL_COLUMN).isin(0, 1)).count()
    if bad_labels:
        errors.append(f"{bad_labels} rows have a label outside {{0, 1, null}}")
    rows = gold.groupBy("split").agg(
        F.count("*").alias("rows"),
        F.count("missed").alias("labelled"),
        F.count(F.when(F.col("missed") == 1, 1)).alias("missed"),
    ).collect()
    for row in rows:
        report["splits"][row["split"]] = {
            "rows": row["rows"], "labelled": row["labelled"], "missed": row["missed"],
            "missed_rate": row["missed"] / row["labelled"] if row["labelled"] else None,
        }
    report["total"] = sum(r["rows"] for r in rows)
    if report["total"] != expected["total"]:
        errors.append(f"total rows {report['total']} != expected {expected['total']}")
    for part in ("train", "valid", "test"):
        got = report["splits"].get(part, {}).get("rows", 0)
        if got != expected[part]:
            errors.append(f"{part} rows {got} != expected {expected[part]}")
    unknown = set(report["splits"]) - {"train", "valid", "test"}
    if unknown:
        errors.append(f"unexpected split values {sorted(map(str, unknown))}")
    errors.extend(check_months(gold))
    try:
        check_split_is_temporal(gold.where(F.col(DECISION_TS_COLUMN).isNotNull()))
    except ValueError as error:
        errors.append(str(error))
    return report, errors


def main():
    from delta.tables import DeltaTable

    from src.lakehouse.bronze import spark_session

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--spark-memory", default="2g")
    args = parser.parse_args()
    source = args.data_dir.resolve() / "gold" / "ml_connection_features"
    spark = spark_session(args.spark_memory)
    try:
        version = DeltaTable.forPath(spark, str(source)).history(1).first().version
        gold = spark.read.format("delta").option("versionAsOf", version).load(str(source))
        report, errors = check_gold(gold)
        print(json.dumps({"gold_delta_version": version, **report}, indent=2), flush=True)
    finally:
        spark.stop()
    if errors:
        print("Gold check FAILED:\n- " + "\n- ".join(errors), file=sys.stderr, flush=True)
        sys.exit(1)
    print("Gold check OK", flush=True)


if __name__ == "__main__":
    main()
