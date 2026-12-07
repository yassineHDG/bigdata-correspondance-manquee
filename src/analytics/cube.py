"""Run the versioned Spark SQL cube queries on the Gold feature table.

Usage:
    python -B -m src.analytics.cube --data-dir data --spark-memory 2g

The queries live in src/analytics/cube_queries.sql. By default the cube only
reads the train split, so that the analysis never looks at the test months.
Pass --splits train,valid,test for the full-year aggregates used by C.
"""

import argparse
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from time import perf_counter

from pyspark.sql import functions as F

from src.ml.config import SPLIT_MONTHS

QUERIES_FILE = Path(__file__).with_name("cube_queries.sql")
SPLITS = tuple(SPLIT_MONTHS)
_NAME = re.compile(r"^-- name: ([a-z0-9_]+)\s*$", re.MULTILINE)


def load_queries(path=QUERIES_FILE):
    """Return {name: sql} from the `-- name:` blocks of the SQL file."""
    text = Path(path).read_text(encoding="utf-8")
    marks = list(_NAME.finditer(text))
    if not marks:
        raise ValueError(f"no `-- name:` query in {path}")
    queries = {}
    for mark, nxt in zip(marks, marks[1:] + [None]):
        body = text[mark.end():nxt.start() if nxt else len(text)]
        sql = "\n".join(
            line for line in body.splitlines() if not line.lstrip().startswith("--")
        ).strip().rstrip(";").strip()
        if mark.group(1) in queries:
            raise ValueError(f"duplicate query name {mark.group(1)!r}")
        queries[mark.group(1)] = sql
    return queries


def run_cube(gold, splits=("train",), queries=None):
    """Register the `gold` view on the chosen splits and run every query."""
    unknown = set(splits) - set(SPLITS)
    if not splits or unknown:
        raise ValueError(f"splits must be a non-empty subset of {SPLITS}, got {splits}")
    # Gold has no Delta statistics on `split`: the predicate on the `month`
    # partition column lets the scan skip the files of the other months.
    months = sorted({m for part in splits for m in SPLIT_MONTHS[part]})
    selected = gold.where(F.col("month").isin(months) & F.col("split").isin(list(splits)))
    selected.createOrReplaceTempView("gold")
    spark = gold.sparkSession
    return {name: spark.sql(sql) for name, sql in (queries or load_queries()).items()}


def write_cube(gold, output, splits, delta_version=None):
    """Write each query result as Parquet under output/<name>/ with a manifest."""
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    results = run_cube(gold, splits)
    manifest = {"splits": list(splits), "delta_version": delta_version,
                "queries_file": "src/analytics/cube_queries.sql", "rows": {}}
    with TemporaryDirectory(prefix=".cube-", dir=output.parent) as directory:
        stage = Path(directory) / output.name
        for name, frame in results.items():
            frame.write.parquet(str(stage / name))
            manifest["rows"][name] = gold.sparkSession.read.parquet(str(stage / name)).count()
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        stage.rename(output)
    return manifest


def main():
    from delta.tables import DeltaTable

    from src.lakehouse.bronze import spark_session

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--spark-memory", default="2g")
    parser.add_argument("--splits", default="train",
                        help="comma-separated parts of the split, default: train")
    args = parser.parse_args()
    splits = tuple(s.strip() for s in args.splits.split(",") if s.strip())
    data_dir = args.data_dir.resolve()
    source = data_dir / "gold/ml_connection_features"
    output = data_dir / "gold/cube" / "_".join(splits)
    spark = spark_session(args.spark_memory)
    spark.conf.set("spark.sql.shuffle.partitions", "96")
    start = perf_counter()
    try:
        version = DeltaTable.forPath(spark, str(source)).history(1).first().version
        gold = spark.read.format("delta").option("versionAsOf", version).load(str(source))
        manifest = write_cube(gold, output, splits, version)
        print(json.dumps(manifest), flush=True)
        hubs = spark.read.parquet(str(output / "risk_cube")).where("grain = 'hub'")
        hubs.select("hub", "pairs", "labelled_pairs", "missed_pairs",
                    F.round("missed_rate", 4).alias("missed_rate"),
                    F.round("in_arr_delay_mean", 2).alias("in_arr_delay_mean"),
                    "in_arr_delay_p90").orderBy(F.desc("missed_rate")).show(20, truncate=False)
        print(f"Cube written to {output} in {perf_counter() - start:.2f} s", flush=True)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
