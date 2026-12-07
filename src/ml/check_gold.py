"""Check the Gold feature table before any training run.

Usage:
    python -B -m src.ml.check_gold --data-dir data

Stops with an error if the schema, the row count or the split counts differ
from the expected values (Gold V1, main @ 5eaa505, issue #30), if the label
`missed` holds anything but 0, 1 or null, or if a model feature is missing
from Gold or is not on the allow list of docs/features-autorisees.md.
"""

import argparse
import json
from pathlib import Path
import sys

from pyspark.sql import functions as F

from src.common.schemas import GOLD_CONNECTION_FEATURES_SCHEMA
from src.ml.feature_policy import check_features
from src.ml.feature_set import FEATURE_COLUMNS, LABEL_COLUMN
from src.ml.split import check_split_is_temporal

EXPECTED_ROWS = {
    "total": 91_714_847,
    "train": 68_527_089,
    "valid": 8_464_164,
    "test": 14_723_594,
}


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
    try:
        check_split_is_temporal(gold)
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
