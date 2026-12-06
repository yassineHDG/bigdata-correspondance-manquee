"""Compare real batch and replay outputs produced from the same frozen inputs."""

import json
import os
from pathlib import Path

from pyspark.sql import SparkSession, functions as F
import pytest

from src.common.schemas import CONNECTION_FEATURES_SCHEMA, GOLD_SCHEMA_VERSION


def assert_feature_parity(batch, streaming):
    expected = {field.name: field.dataType for field in CONNECTION_FEATURES_SCHEMA}
    for name, frame in (("batch", batch), ("streaming", streaming)):
        assert len(frame.columns) == len(expected) and {f.name: f.dataType for f in frame.schema} == expected, name
        assert frame.take(1), f"Empty {name} parity output"
        invalid = frame.groupBy("connection_id").count().where(F.col("connection_id").isNull() | (F.col("count") != 1))
        assert not invalid.take(1), f"Null or duplicate connection_id in {name}"

    compared = batch.withColumn("_batch", F.lit(True)).alias("b").join(
        streaming.withColumn("_streaming", F.lit(True)).alias("s"), "connection_id", "full"
    )
    different = F.array_compact(F.array(*(
        F.when(~F.col(f"b.{column}").eqNullSafe(F.col(f"s.{column}")), F.lit(column))
        for column in expected if column != "connection_id"
    )))
    mismatches = compared.select("connection_id", "_batch", "_streaming", different.alias("different")).where(
        F.col("_batch").isNull() | F.col("_streaming").isNull() | (F.size("different") > 0)
    ).take(10)
    assert not mismatches, f"Batch/streaming feature differences: {mismatches}"


def test_frozen_batch_and_streaming_feature_parity():
    path = os.environ.get("VOLS_PARITY_DIR")
    if not path:
        pytest.skip("Requires matching batch and streaming outputs from the frozen inputs")
    batch, streaming = (Path(path).resolve() / name for name in ("batch", "streaming"))
    manifests = [json.loads((side / "manifest.json").read_text(encoding="utf-8")) for side in (batch, streaming)]
    for key in ("fixture_id", "max_metar_age_min", "schema_version"):
        assert manifests[0][key] == manifests[1][key], key
    assert manifests[0]["schema_version"] == GOLD_SCHEMA_VERSION

    spark = (SparkSession.builder.master("local[2]").config("spark.driver.memory", "2g")
             .config("spark.sql.session.timeZone", "UTC").getOrCreate())
    try:
        assert_feature_parity(*(spark.read.parquet(str(side / "features")) for side in (batch, streaming)))
    finally:
        spark.stop()
