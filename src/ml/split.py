"""Temporal split. A random split is forbidden (CDC section 6)."""

from pyspark.sql import functions as F

from src.ml.config import DECISION_TS_COLUMN, SPLIT_MONTHS


def add_split_column(df, months=SPLIT_MONTHS, ts_column=DECISION_TS_COLUMN):
    """Tag each row train / valid / test from the month of its decision time.

    Rows whose month is in no part get a null split and are dropped later.
    """
    all_months = [m for part in months.values() for m in part]
    if len(all_months) != len(set(all_months)):
        raise ValueError("a month belongs to more than one split part")

    month = F.month(F.col(ts_column))
    split = F.lit(None).cast("string")
    for part, part_months in months.items():
        split = F.when(month.isin(part_months), F.lit(part)).otherwise(split)
    return df.withColumn("split", split)


def check_split_is_temporal(df, ts_column=DECISION_TS_COLUMN):
    """Raise if any train row is later than a valid row, or valid than test."""
    bounds = {
        row["split"]: (row["first"], row["last"])
        for row in df.groupBy("split")
        .agg(F.min(ts_column).alias("first"), F.max(ts_column).alias("last"))
        .collect()
        if row["split"] is not None
    }
    order = [part for part in ("train", "valid", "test") if part in bounds]
    for before, after in zip(order, order[1:]):
        if bounds[before][1] >= bounds[after][0]:
            raise ValueError(f"{before} overlaps {after} in time")
