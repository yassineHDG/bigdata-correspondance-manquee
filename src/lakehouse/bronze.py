"""Load the fixed BTS/IEM perimeter into append-only local Bronze Delta tables."""

import argparse
import csv
from io import TextIOWrapper
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import ZipFile

from delta import configure_spark_with_delta_pip
from pyspark.sql import SparkSession, functions as F
import yaml

from scripts.download_data import acquire_metar


def spark_session(memory):
    builder = (
        SparkSession.builder.appName("Vols Bronze").master("local[2]")
        .config("spark.driver.memory", memory)
        .config("spark.executor.memory", memory)
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "8")
        .config("spark.sql.adaptive.coalescePartitions.enabled", "false")
        .config("spark.sql.csv.parser.columnPruning.enabled", "false")
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        .config("spark.jars.repositories", "https://repo.maven.apache.org/maven2")
    )
    spark = configure_spark_with_delta_pip(builder).getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    return spark


def read_csv(spark, path):
    return (
        spark.read.option("header", True).option("inferSchema", False)
        .option("mode", "FAILFAST").option("escape", '"').csv(str(path))
    )


def extract_flight_csv(archive, path):
    with ZipFile(archive) as source:
        members = [item for item in source.infolist() if item.filename.lower().endswith(".csv")]
        if len(members) != 1:
            raise ValueError(f"Expected one CSV in {archive}, got {len(members)}")
        member = members[0]
        with source.open(member) as stream:
            with path.open("wb") as output:
                shutil.copyfileobj(stream, output)
    return f"bts/{archive.name}::{member.filename}"


def append_batch(frame, target, source, partitions):
    (
        frame.withColumn("source", F.lit(source))
        .withColumn("ingested_at", F.current_timestamp())
        .repartition(8, partitions[-1])
        .write.format("delta").mode("append").partitionBy(*partitions)
        .option("txnAppId", f"vols-bronze:{source}").option("txnVersion", 0)
        .save(str(target))
    )


def load_flights(spark, root, year, config, target):
    months = []
    expected = {}
    origins = set()
    carrier = F.col("Reporting_Airline").isin(config["reporting_airlines"])
    inbound = F.col("Dest").isin(config["hubs"])
    origin_is_hub = F.col("Origin").isin(config["hubs"])
    retained = carrier & (inbound | origin_is_hub)
    with TemporaryDirectory(prefix="vols-bts-") as directory:
        for month in range(1, 13):
            archive = root / "bts" / f"On_Time_Reporting_Carrier_On_Time_Performance_1987_present_{year}_{month}.zip"
            raw_csv = Path(directory) / f"flights-{month:02d}.csv"
            if month == 1:
                start = perf_counter()
            source = extract_flight_csv(archive, raw_csv)
            with raw_csv.open(newline="", encoding="utf-8-sig") as handle:
                header = next(csv.reader(handle))
            frame = read_csv(spark, raw_csv)
            # BTS appends an unnamed empty field. Preserve named columns, reject
            # unexpected unnamed values rather than losing source data silently.
            unnamed = [name for name, original in zip(frame.columns, header, strict=True) if not original]
            if len(unnamed) > 1:
                raise ValueError(f"Unexpected unnamed BTS fields: {archive}")
            extra = F.col(unnamed[0]) if unnamed else F.lit(None)
            stats = frame.agg(
                F.count("*").alias("read"),
                F.count(F.when(carrier, 1)).alias("carrier"),
                F.count(F.when(retained, 1)).alias("hub"),
                F.count(extra).alias("unnamed_values"),
                F.collect_set(
                    F.when(carrier & inbound & ~origin_is_hub, F.struct("Origin", "OriginState"))
                ).alias("origins"),
            ).first().asDict()
            origins.update((row.Origin, row.OriginState) for row in stats.pop("origins"))
            if stats.pop("unnamed_values"):
                raise ValueError(f"Unexpected data in unnamed BTS field: {archive}")
            append_batch(frame.where(retained).drop(*unnamed), target, source, ["Year", "Month", "Origin"])
            if month == 12:
                end = perf_counter()
            if stats["hub"]:
                expected[source] = stats["hub"]
            months.append({"month": month, **stats})
    for row in months:
        print(f"BTS {year}-{row['month']:02d}: {row}", flush=True)
    return months, expected, origins, end - start


def reduction(read, retained):
    return 100 * (1 - retained / read) if read else "non calculable"


def reconcile(table, expected):
    actual = {row.source: row["count"] for row in table.groupBy("source").count().collect()}
    if actual != expected:
        raise RuntimeError(f"Bronze count mismatch: expected {expected}, got {actual}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--config", type=Path, default=Path("config/perimeter.yaml"))
    parser.add_argument("--spark-memory", default="2g")
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    year = config["year"]
    root = args.data_dir.resolve()
    flights_path = root / "bronze" / "flights"
    metar_path = root / "bronze" / "metar"
    spark = spark_session(args.spark_memory)
    try:
        months, flight_manifest, origins, duration = load_flights(spark, root, year, config, flights_path)
        flights = spark.read.format("delta").load(str(flights_path))
        reconcile(flights, flight_manifest)
        archives, stations, unverified, no_observations = acquire_metar(origins, root / "metar", year, config["hubs"])
        weather_manifest = {}
        for path, count in archives.items():
            if count:
                source = path.relative_to(root).as_posix()
                observations = (
                    read_csv(spark, path)
                    .withColumn("year", F.substring("valid", 1, 4))
                    .withColumn("month", F.substring("valid", 6, 2))
                )
                append_batch(observations, metar_path, source, ["year", "month", "station"])
                weather_manifest[source] = count
        weather = spark.read.format("delta").load(str(metar_path))
        reconcile(weather, weather_manifest)
        expected_station_months = {
            (station, f"{month:02d}")
            for station in set(config["hubs"]) | set(stations.values())
            for month in range(1, 13)
        }
        observed_station_months = {
            (row.station, row.month)
            for row in weather.select("station", "month").distinct().collect()
        }
        missing_station_months = [
            {"station": station, "month": month}
            for station, month in sorted(expected_station_months - observed_station_months)
        ]
        totals = {key: sum(row[key] for row in months) for key in ("read", "carrier", "hub")}
        for row in [*months, totals]:
            row["reduction_pct"] = reduction(row["read"], row["hub"])
        report = {
            "year": year, "monthly": months, "annual": totals, "bts_seconds": duration,
            "bronze_flights": sum(flight_manifest.values()), "bronze_metar": sum(weather_manifest.values()),
            "origin_station_mapping": stations, "unverified_origins": unverified,
            "stations_without_observations": no_observations,
            "metar_missing_station_months": missing_station_months,
        }
        result = json.dumps(report, ensure_ascii=False, indent=2)
        (root / "bronze" / "report.json").write_text(result + "\n", encoding="utf-8")
        print(result, flush=True)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()