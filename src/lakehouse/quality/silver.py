"""Great Expectations checks and row-level Silver rejection accounting."""

import json

import great_expectations as gx
from pyspark.sql import functions as F


def validate_accepted(frame, name, column):
    context = gx.get_context(mode="ephemeral")
    source = context.data_sources.add_spark(name=f"silver_{name}")
    asset = source.add_dataframe_asset(name=name)
    batch = asset.add_batch_definition_whole_dataframe("input").get_batch(
        batch_parameters={"dataframe": frame.select(column)}
    )
    return batch.validate(
        gx.expectations.ExpectColumnValuesToBeInSet(column=column, value_set=["accepted"]),
        result_format="SUMMARY",
    )


def check_input(frame, name, report_dir):
    """Run GX on the row classification used by the Silver admission gate."""
    result = validate_accepted(frame, name, "quality_status")
    (report_dir / f"gx_{name}.json").write_text(json.dumps(result.to_json_dict(), indent=2) + "\n", encoding="utf-8")
    return result.result["element_count"], result.result["unexpected_count"]


def write_delta(frame, path):
    frame.write.format("delta").mode("errorifexists").save(str(path))


def reconcile_quality(frame, name, root):
    total, rejected = check_input(frame, name, root)
    counts = {row.quality_status: row["count"] for row in frame.groupBy("quality_status").count().collect()}
    accepted = counts.pop("accepted", 0)
    if sum(counts.values()) != rejected or total != accepted + rejected:
        raise RuntimeError(f"GX and Silver rejection counts differ for {name}")
    write_delta(frame.where(F.col("quality_status") != "accepted"), root / f"rejected_{name}")
    return {"bronze": total, "accepted": accepted, "rejected": rejected, "by_reason": counts}
