"""Build the Silver flights and connections tables from the local Bronze snapshot."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from pyspark import StorageLevel
from pyspark.sql import Window, functions as F, types as T
import yaml

from scripts.download_data import verified_stations
from src.lakehouse.bronze import spark_session
from src.lakehouse.label import MAX_SCHEDULED_LAYOVER, is_admissible, missed_label
from src.lakehouse.quality.silver import reconcile_quality, validate_accepted, write_delta
from src.lakehouse.silver_time import airport_zone, resolve_flight_times


def airport_reference(spark, raw, metar_root, year):
    catalog = metar_root / "metadata/AZOS.geojson"
    if not catalog.is_file() or not (metar_root / "metadata/stations.cache.json.gz").is_file():
        raise FileNotFoundError("The airport reference snapshots from Bronze are required")
    airports = {
        (row.airport, row.state)
        for row in raw.select(F.explode(F.array(
            F.struct(F.col("Origin").alias("airport"), F.col("OriginState").alias("state")),
            F.struct(F.col("Dest").alias("airport"), F.col("DestState").alias("state")),
        )).alias("ref")).select("ref.*").distinct().collect()
        if row.airport and row.state
    }
    mapping, _ = verified_stations(airports, metar_root, year)
    zones = {}
    for feature in json.loads(catalog.read_text(encoding="utf-8"))["features"]:
        props = feature["properties"]
        area = props["state"] if props["country"] == "US" else props["country"]
        if props["tzname"]:
            zones.setdefault((props["sid"], area), set()).add(props["tzname"])
    rows = []
    for airport, state in sorted(airports):
        station = mapping.get(airport)
        candidates = zones.get((station, state), set())
        if len(candidates) == 1:
            rows.append((airport, state, station, next(iter(candidates))))
    return spark.createDataFrame(rows, "airport string, state string, station string, tz string")


CLOCKS = ("crs_dep", "crs_arr", "dep", "arr")
TIME_FIELDS = "struct<" + ",".join(f"{name}_ts_utc:timestamp" for name in CLOCKS) + ">"
FLIGHT_KEY = ("FlightDate", "Reporting_Airline", "Flight_Number_Reporting_Airline", "Origin", "Dest", "CRSDepTime")


def prepare_flights(raw, reference):
    referenced = raw
    for airport, state, role in (("Origin", "OriginState", "origin"), ("Dest", "DestState", "dest")):
        lookup = reference.select(
            F.col("airport").alias(airport), F.col("state").alias(state),
            F.col("station").alias(f"{role}_station"), F.col("tz").alias(f"{role}_tz"),
        )
        referenced = referenced.join(F.broadcast(lookup), [airport, state], "left")

    resolve = F.udf(resolve_flight_times, TIME_FIELDS)
    numeric = lambda name: F.col(name).cast("double")
    keys_missing = F.lit(False)
    for name in FLIGHT_KEY:
        keys_missing |= F.col(name).isNull() | (F.trim(F.col(name)) == "")
    invalid_flags = ~F.coalesce(
        numeric("Cancelled").isin(0, 1) & numeric("Diverted").isin(0, 1), F.lit(False)
    )
    times = resolve(
        "FlightDate", "CRSDepTime", "CRSArrTime", numeric("CRSElapsedTime"),
        "DepTime", "ArrTime", numeric("DepDelay"), numeric("ArrDelay"), numeric("DivArrDelay"),
        numeric("Cancelled") == 1, numeric("Diverted") == 1, numeric("DivReachedDest") == 1,
        "origin_tz", "dest_tz",
    )
    frame = referenced.withColumn("times", times).select("*", "times.*").drop("times")
    reason = (
        F.when(keys_missing, "missing_flight_key")
        .when(invalid_flags, "invalid_status_flags")
        .when(F.col("origin_tz").isNull() | F.col("dest_tz").isNull(), "airport_timezone_missing")
        .when(F.col("crs_dep_ts_utc").isNull(), "unresolved_scheduled_times")
    )
    # A canonical key that occurs twice keeps a valid row first. The full
    # source payload provides a stable tie-break and remains available to audit.
    payload = F.to_json(F.struct(*(F.col(name) for name in sorted(raw.columns))))
    frame = frame.withColumn("flight_id", F.concat_ws("|", *FLIGHT_KEY)).withColumn(
        "quality_status", reason
    )
    duplicates = Window.partitionBy("flight_id").orderBy(
        F.col("quality_status").asc_nulls_first(), F.sha2(payload, 256)
    )
    return frame.withColumn(
        "quality_status",
        F.coalesce("quality_status", F.when(F.row_number().over(duplicates) > 1, "duplicate_flight"), F.lit("accepted")),
    )


def cleaned_flights(prepared):
    frame = prepared.where(F.col("quality_status") == "accepted").select(
        "flight_id", "source", F.to_date("FlightDate").alias("flight_date"),
        F.col("Reporting_Airline").alias("reporting_airline"),
        F.col("Flight_Number_Reporting_Airline").alias("flight_number"),
        F.col("Origin").alias("origin"), F.col("Dest").alias("dest"),
        "origin_station", "dest_station", "origin_tz", "dest_tz",
        F.when(F.length(F.trim("Tail_Number")) > 0, F.upper(F.trim("Tail_Number"))).alias("tail_number"),
        (F.col("Cancelled").cast("double") == 1).alias("cancelled"),
        (F.col("Diverted").cast("double") == 1).alias("diverted"),
        F.col("Distance").cast("double").alias("distance_mi"),
        F.when(
            (F.col("Cancelled").cast("double") == 0) & (F.col("Diverted").cast("double") == 0)
            & F.col("arr_ts_utc").isNotNull(), F.col("ArrDelay").cast("double")
        ).alias("arr_delay_min"),
        *(f"{name}_ts_utc" for name in CLOCKS),
    )
    for name in CLOCKS:
        zone = "origin_tz" if name.endswith("dep") else "dest_tz"
        frame = frame.withColumn(
            f"{name}_ts_local", F.from_utc_timestamp(f"{name}_ts_utc", F.col(zone)).cast("timestamp_ntz")
        )
    return frame


def prepare_metar(raw):
    frame = raw.withColumn(
        "observed_at_utc", F.try_to_timestamp("valid", F.lit("yyyy-MM-dd HH:mm"))
    )
    status = (
        F.when(F.col("station").isNull() | (F.trim("station") == ""), "missing_station")
        .when(F.col("observed_at_utc").isNull(), "invalid_observation_time")
        .when(F.col("metar").isNull() | F.trim("metar").isin("", "M"), "missing_metar_text")
    )
    unique = Window.partitionBy("station", "observed_at_utc").orderBy(
        status.asc_nulls_first(), F.col("metar"), F.col("source")
    )
    return frame.withColumn(
        "quality_status", F.coalesce(status, F.when(F.row_number().over(unique) > 1, "duplicate_station_time"), F.lit("accepted"))
    )


def same_utc_hour(observed):
    # The Spark session runs in UTC.
    return F.date_trunc("hour", observed) == F.date_trunc("hour", "crs_dep_ts_utc")


def metar_before_t(flights, observations, hubs):
    """Attach the latest report before T and expose it separately if it is in T's UTC hour."""
    targets = flights.where(F.col("dest").isin(hubs)).select(
        "flight_id", F.col("crs_dep_ts_utc").alias("instant"),
        F.explode(F.array(
            F.struct(F.lit("origin").alias("endpoint"), F.col("origin_station").alias("station")),
            F.struct(F.lit("hub").alias("endpoint"), F.col("dest_station").alias("station")),
        )).alias("target"),
    ).select("flight_id", "instant", "target.*").where(F.col("station").isNotNull())
    reports = observations.select(
        "station", F.col("observed_at_utc").alias("instant"),
        F.struct("observed_at_utc", "metar", "sknt", "vsby", "wxcodes", "source").alias("observation"),
    )
    events = targets.unionByName(reports, allowMissingColumns=True)
    timeline = Window.partitionBy("station").orderBy(
        F.col("instant"), F.col("flight_id").isNull()
    ).rowsBetween(Window.unboundedPreceding, Window.currentRow)
    matches = (
        events.withColumn("latest", F.last("observation", ignorenulls=True).over(timeline))
        .where(F.col("flight_id").isNotNull())
        .groupBy("flight_id").agg(*[
            F.first(F.when(F.col("endpoint") == endpoint, F.col("latest")), ignorenulls=True).alias(f"{endpoint}_metar")
            for endpoint in ("origin", "hub")
        ])
    )
    joined = flights.join(matches, "flight_id", "left")
    return joined.withColumns({
        f"{side}_hourly_metar": F.when(same_utc_hour(f"{side}_metar.observed_at_utc"), F.col(f"{side}_metar"))
        for side in ("origin", "hub")
    })


def rotations(flights):
    sequence = Window.partitionBy("tail_number").orderBy("crs_dep_ts_utc", "flight_id")
    previous = flights.where(F.col("tail_number").isNotNull()).select(
        "flight_id", F.lag("flight_id").over(sequence).alias("prev_flight_id")
    )
    return flights.join(previous, "flight_id", "left")


def connection_result(in_arrival, out_departure, actual_arrival, actual_departure, in_cancelled, out_cancelled, hub, zone):
    def instant(seconds):
        return datetime.fromtimestamp(seconds, timezone.utc) if seconds is not None else None

    if not is_admissible(hub, hub, instant(in_arrival), instant(out_departure), hub=hub, hub_timezone=airport_zone(zone)):
        return False, None, None
    missed = missed_label(
        instant(actual_arrival), instant(actual_departure),
        inbound_cancelled=in_cancelled, outbound_cancelled=out_cancelled,
    )
    reason = ("inbound_cancelled" if in_cancelled else "actual_time_missing") if missed is None else None
    return True, missed, reason


def reconstruct_connections(flights, hubs):
    # Same hub and UTC hour buckets bound the join. The shared label module
    # makes the actual eligibility decision, including the exact bounds.
    hours = int(MAX_SCHEDULED_LAYOVER.total_seconds() // 3600)
    inbound = flights.where(F.col("dest").isin(hubs)).select(
        F.col("dest").alias("hub"), F.col("dest_tz").alias("hub_tz"),
        F.col("flight_id").alias("in_flight_id"), F.col("cancelled").alias("in_cancelled"),
        F.col("arr_delay_min").alias("in_arr_delay_min"),
        *(F.col(name).alias(f"in_{name}") for name in (
            "crs_dep_ts_utc", "crs_dep_ts_local", "crs_arr_ts_utc", "crs_arr_ts_local", "arr_ts_utc", "arr_ts_local",
        )),
    )
    outbound = flights.where(F.col("origin").isin(hubs)).select(
        F.col("origin").alias("hub"), F.col("flight_id").alias("out_flight_id"),
        F.col("cancelled").alias("out_cancelled"),
        *(F.col(name).alias(f"out_{name}") for name in ("crs_dep_ts_utc", "crs_dep_ts_local", "dep_ts_utc", "dep_ts_local")),
    )
    arrival_hour = F.floor(F.col("in_crs_arr_ts_utc").cast("long") / 3600)
    candidates = inbound.withColumn(
        "utc_hour", F.explode(F.sequence(arrival_hour, arrival_hour + hours))
    ).withColumn("hub_day", F.to_date("in_crs_arr_ts_local")).join(
        outbound.withColumn("utc_hour", F.floor(F.col("out_crs_dep_ts_utc").cast("long") / 3600))
        .withColumn("hub_day", F.to_date("out_crs_dep_ts_local")),
        ["hub", "hub_day", "utc_hour"],
    ).where(F.col("in_flight_id") != F.col("out_flight_id"))
    label = F.udf(connection_result, "struct<admissible:boolean,missed:int,unlabelled_reason:string>")
    times = [F.col(name).cast("long") for name in (
        "in_crs_arr_ts_utc", "out_crs_dep_ts_utc", "in_arr_ts_utc", "out_dep_ts_utc",
    )]
    return (
        candidates.withColumn("result", label(*times, "in_cancelled", "out_cancelled", "hub", "hub_tz"))
        .where(F.col("result.admissible"))
        .withColumn("connection_id", F.concat_ws(">", "in_flight_id", "out_flight_id"))
        .select("*", "result.missed", "result.unlabelled_reason")
        .drop("utc_hour", "hub_day", "result")
    )


def share(count, total):
    return count / total if total else None


def validate_metar_join(flights, hubs, output):
    associations = {
        "missing_origin": "origin_metar", "missing_hub": "hub_metar",
        "missing_hourly_origin": "origin_hourly_metar", "missing_hourly_hub": "hub_hourly_metar",
    }
    valid = F.lit(True)
    for name in associations.values():
        observed = F.col(f"{name}.observed_at_utc")
        eligible = observed < F.col("crs_dep_ts_utc")
        if name.endswith("_hourly_metar"):
            eligible &= same_utc_hour(observed)
        valid &= F.col(name).isNull() | F.coalesce(eligible, F.lit(False))

    checked = flights.withColumn("metar_join_status", F.when(valid, "accepted").otherwise("invalid"))
    result = validate_accepted(checked, "metar_join", "metar_join_status")
    weather = flights.where(F.col("dest").isin(hubs)).agg(
        F.count("*").alias("inbound"),
        *(F.count(F.when(F.col(name).isNull(), 1)).alias(metric) for metric, name in associations.items()),
        *(F.count(F.when(F.col(f"{station}_station").isNull(), 1)).alias(f"no_station_{side}")
          for side, station in (("origin", "origin"), ("hub", "dest"))),
    ).first().asDict()
    for metric in associations:
        weather[f"{metric}_rate"] = share(weather[metric], weather["inbound"])
    audit = {"validation": result.to_json_dict(), "coverage": weather}
    (output / "gx_metar_join.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
    if not result.success:
        raise RuntimeError(f"Invalid METAR matches on {result.result['unexpected_count']} flights. Coverage: {weather}")
    return weather


def metrics(connections, raw, quality, weather):
    missing_tail = raw.agg(F.count(F.when(F.col("Tail_Number").isNull() | (F.trim("Tail_Number") == ""), 1))).first()[0]
    labels = {row.unlabelled_reason or str(row.missed): row["count"] for row in
              connections.groupBy("missed", "unlabelled_reason").count().collect()}
    positive, negative = labels.get("1", 0), labels.get("0", 0)
    unlabelled = {reason: labels.get(reason, 0) for reason in ("inbound_cancelled", "actual_time_missing")}
    total = sum(labels.values())
    return {
        "quality": quality,
        "missing_tail": {"count": missing_tail, "rate": share(missing_tail, quality["flights"]["bronze"])},
        "metar_before_t": weather,
        "connections": {
            "total": total, "positive": positive, "negative": negative,
            "labelled": positive + negative, "positive_rate": share(positive, positive + negative),
            "unlabelled": {reason: {"count": n, "rate": share(n, total)} for reason, n in unlabelled.items()},
        },
    }


def build(spark, root, config, output):
    raw = spark.read.format("delta").load(str(root / "bronze/flights"))
    weather = spark.read.format("delta").load(str(root / "bronze/metar"))
    reference = airport_reference(spark, raw, root / "metar", config["year"])
    prepared = prepare_flights(raw, reference).persist(StorageLevel.DISK_ONLY)
    observations = prepare_metar(weather).persist(StorageLevel.DISK_ONLY)
    try:
        quality = {
            "flights": reconcile_quality(prepared, "flights", output),
            "metar": reconcile_quality(observations, "metar", output),
        }
        flights = metar_before_t(
            rotations(cleaned_flights(prepared)), observations.where(F.col("quality_status") == "accepted"), config["hubs"]
        ).persist(StorageLevel.DISK_ONLY)
        try:
            metar_coverage = validate_metar_join(flights, config["hubs"], output)
            write_delta(flights, output / "flights")
        finally:
            flights.unpersist()
    finally:
        prepared.unpersist()
        observations.unpersist()
    flights = spark.read.format("delta").load(str(output / "flights"))
    write_delta(reconstruct_connections(flights, config["hubs"]), output / "connections")
    connections = spark.read.format("delta").load(str(output / "connections"))
    report = metrics(connections, raw, quality, metar_coverage)
    text = json.dumps(report, indent=2)
    (output / "report.json").write_text(text + "\n", encoding="utf-8")
    print(text, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--config", type=Path, default=Path("config/perimeter.yaml"))
    parser.add_argument("--spark-memory", default="2g")
    args = parser.parse_args()
    root = args.data_dir.resolve()
    output = root / "silver"
    if output.exists():
        parser.error(f"Silver already exists: {output}")
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    spark = spark_session(args.spark_memory)
    spark.conf.set("spark.sql.shuffle.partitions", "96")
    try:
        with TemporaryDirectory(prefix=".silver-", dir=root) as directory:
            staging = Path(directory) / "silver"
            staging.mkdir()
            build(spark, root, config, staging)
            staging.rename(output)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
