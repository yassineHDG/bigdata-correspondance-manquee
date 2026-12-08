"""Replay scheduled departures from BTS Silver Delta into Kafka."""

import argparse
from datetime import datetime, timezone
from math import isfinite
from pathlib import Path
from time import monotonic, sleep

TOPIC = "vols"
SCHEDULED_FIELDS = (
    "crs_dep_ts_utc", "crs_arr_ts_utc", "crs_dep_ts_local", "crs_arr_ts_local",
)


def utc_instant(value):
    try:
        instant = datetime.fromisoformat(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("expected an ISO 8601 UTC instant") from error
    if instant.tzinfo is None or instant.utcoffset() != timezone.utc.utcoffset(instant):
        raise argparse.ArgumentTypeError("expected an explicit UTC offset (Z or +00:00)")
    return instant


def departure_events(flights, start, end):
    from pyspark.sql import functions as F

    departure = F.col("crs_dep_ts_utc")
    payload = F.struct(
        F.col("flight_id"), *map(F.col, SCHEDULED_FIELDS),
        F.col("reporting_airline").alias("carrier"),
        F.col("origin"), F.col("dest"), F.col("tail_number"), F.col("prev_flight_id"),
    )
    return (
        flights.where((departure >= F.lit(start)) & (departure < F.lit(end)))
        .select(F.unix_micros(departure).alias("departure_us"), "flight_id", F.to_json(payload, {
            "timeZone": "UTC",
            "timestampFormat": "yyyy-MM-dd'T'HH:mm:ss.SSSSSSXXX",
            "timestampNTZFormat": "yyyy-MM-dd'T'HH:mm:ss.SSSSSS",
            "ignoreNullFields": "false",
        }).alias("payload"))
        .orderBy("departure_us", "flight_id")
    )


def replay(events, send, speed, clock=monotonic, wait=sleep):
    """Send the sorted iterator at absolute deadlines relative to its first event."""
    if not isfinite(speed) or speed <= 0:
        raise ValueError("speed must be a finite positive number")
    count = 0
    for departure_us, flight_id, payload in events:
        if count == 0:
            first_departure = departure_us
            started = clock()
        deadline = started + (departure_us - first_departure) / (1_000_000 * speed)
        remaining = deadline - clock()
        if remaining > 0:
            wait(remaining)
        send(flight_id, payload)
        count += 1
    return count


def publish(producer, flight_id, payload):
    def delivered(error, _message):
        if error is not None:
            raise RuntimeError(f"Kafka delivery failed for {flight_id}: {error}")

    producer.produce(TOPIC, key=flight_id, value=payload, on_delivery=delivered)
    if producer.flush(10):
        raise TimeoutError(f"Kafka did not acknowledge {flight_id}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--bootstrap-server", default="127.0.0.1:9092")
    parser.add_argument("--start", type=utc_instant, required=True, help="UTC, inclusive")
    parser.add_argument("--end", type=utc_instant, required=True, help="UTC, exclusive")
    parser.add_argument("--speed", type=float, default=1.0, help="Replay acceleration (default: 1×)")
    parser.add_argument("--spark-memory", default="2g")
    args = parser.parse_args()
    if args.start >= args.end:
        parser.error("--start must be before --end")
    if not isfinite(args.speed) or args.speed <= 0:
        parser.error("--speed must be a finite positive number")

    from confluent_kafka import Producer
    from src.lakehouse.bronze import spark_session

    producer = Producer({
        "bootstrap.servers": args.bootstrap_server,
        "enable.idempotence": True,
        "message.timeout.ms": 10000,
    })
    spark = spark_session(args.spark_memory)
    started = monotonic()
    try:
        flights = spark.read.format("delta").load(str(args.data_dir.resolve() / "silver" / "flights"))
        events = departure_events(flights, args.start, args.end)
        count = replay(events.toLocalIterator(prefetchPartitions=False),
                       lambda key, body: publish(producer, key, body), args.speed)
        print(f"Simulation par rejeu — {count} departures sent to {TOPIC} in {monotonic() - started:.2f}s")
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
