"""Point-in-time rules of compute_connection_features on hand-written fixture rows.

The rows below are test fixtures, not project data.
"""

from datetime import date, datetime, timedelta
import random

import pytest

pyspark = pytest.importorskip("pyspark")
from pyspark.sql import SparkSession, types as T  # noqa: E402

from src.common.features import HISTORY_DAYS, MAX_METAR_AGE_MIN, compute_connection_features  # noqa: E402
from src.common.schemas import CONNECTION_FEATURES_SCHEMA  # noqa: E402

AGE_LIMIT = MAX_METAR_AGE_MIN
METAR = T.StructType([
    T.StructField(name, T.TimestampType() if name == "observed_at_utc" else T.StringType())
    for name in ("station", "observed_at_utc", "metar", "sknt", "vsby", "wxcodes", "source")
])
FLIGHTS = T.StructType([
    T.StructField("flight_id", T.StringType()), T.StructField("origin", T.StringType()),
    T.StructField("dest", T.StringType()), T.StructField("reporting_airline", T.StringType()),
    T.StructField("distance_mi", T.DoubleType()), T.StructField("origin_tz", T.StringType()),
    T.StructField("crs_dep_ts_utc", T.TimestampType()), T.StructField("crs_dep_ts_local", T.TimestampNTZType()),
    T.StructField("crs_arr_ts_utc", T.TimestampType()), T.StructField("arr_ts_utc", T.TimestampType()),
    T.StructField("arr_delay_min", T.DoubleType()), T.StructField("prev_flight_id", T.StringType()),
    T.StructField("origin_metar", METAR), T.StructField("hub_metar", METAR),
])
PAIRS = T.StructType([
    *(T.StructField(n, T.StringType()) for n in ("connection_id", "in_flight_id", "out_flight_id", "hub")),
    *(T.StructField(n, T.TimestampType()) for n in ("in_crs_dep_ts_utc", "in_crs_arr_ts_utc", "out_crs_dep_ts_utc")),
    *(T.StructField(n, T.TimestampNTZType()) for n in ("in_crs_dep_ts_local", "in_crs_arr_ts_local",
                                                        "out_crs_dep_ts_local")),
])
FACTS = T.StructType([
    T.StructField("flight_id", T.StringType()), T.StructField("fact", T.StringType()),
    T.StructField("value", T.DoubleType()), T.StructField("actual_at_utc", T.TimestampType()),
    T.StructField("available_at_utc", T.TimestampType()),
])


@pytest.fixture(scope="module")
def spark():
    session = (SparkSession.builder.master("local[1]").appName("features-tests")
               .config("spark.ui.enabled", "false").config("spark.sql.shuffle.partitions", "1")
               .config("spark.sql.session.timeZone", "UTC").getOrCreate())
    yield session
    session.stop()


def utc(day, hour, minute=0):
    return datetime(2024, 7, day, hour, minute)


def report(observed, metar="KATL 101552Z 18008KT 10SM FEW040 30/20 A3001", sknt="8.00", vsby="10.00"):
    return ("ATL", observed, metar, sknt, vsby, "M", "test")


def flight(fid, origin, dest, dep, arr, *, actual_arr=None, delay=None, prev=None,
           origin_metar=None, hub_metar=None, airline="DL"):
    # All fixture airports are in UTC so that local and UTC clocks coincide.
    return (fid, origin, dest, airline, 500.0, "UTC", dep, dep, arr, actual_arr, delay, prev, origin_metar, hub_metar)


def connection(cid, inbound, outbound):
    return (cid, inbound[0], outbound[0], inbound[2], inbound[6], inbound[8], outbound[6],
            inbound[7], inbound[8], outbound[7])


def run(spark, pairs, flights, facts=(), age=AGE_LIMIT):
    rows = compute_connection_features(
        spark.createDataFrame(pairs, PAIRS), spark.createDataFrame(flights, FLIGHTS),
        spark.createDataFrame(list(facts), FACTS), max_metar_age_min=age,
    )
    assert {f.name: f.dataType for f in rows.schema} == {f.name: f.dataType for f in CONNECTION_FEATURES_SCHEMA}
    return {row.connection_id: row for row in rows.collect()}


def test_schedule_features_and_rotation(spark):
    t = utc(10, 16)
    before = flight("P1", "MCO", "DTW", utc(10, 11), utc(10, 13), actual_arr=t - timedelta(minutes=1), delay=12.0)
    at_t = flight("P2", "MCO", "DTW", utc(10, 11), utc(10, 13), actual_arr=t, delay=30.0)
    late = flight("P3", "MCO", "DTW", utc(10, 11), utc(10, 13), actual_arr=t + timedelta(minutes=5), delay=40.0)
    inbound = [flight(f"I{n}", "DTW", "ATL", t, utc(10, 18), prev=p) for n, p in enumerate(["P1", "P2", "P3", None])]
    out = flight("O", "ATL", "LGA", utc(10, 19, 30), utc(10, 21), airline="AA")
    rows = run(spark, [connection(f"C{n}", i, out) for n, i in enumerate(inbound)],
               [before, at_t, late, *inbound, out])

    row = rows["C0"]
    assert (row.sched_layover_min, row.mct_min, row.layover_margin_min) == (90.0, 45, 45.0)
    assert (row.in_crs_dep_hour_local, row.in_crs_arr_hour_local, row.out_crs_dep_hour_local) == (16, 18, 19)
    assert row.day_of_week == 3  # 10 July 2024 is a Wednesday (ISO 3).
    assert (row.in_carrier, row.out_carrier, row.same_carrier, row.in_origin, row.out_dest) == ("DL", "AA", 0, "DTW", "LGA")
    assert (row.prev_leg_arrived, row.prev_leg_arr_delay_min, row.sched_turnaround_min) == (1, 12.0, 180.0)
    # Arrival exactly at T or after T is not known at T.
    assert (rows["C1"].prev_leg_arrived, rows["C1"].prev_leg_arr_delay_min) == (0, None)
    assert (rows["C2"].prev_leg_arrived, rows["C2"].prev_leg_arr_delay_min) == (0, None)
    assert (rows["C3"].prev_leg_arrived, rows["C3"].sched_turnaround_min) == (0, None)


@pytest.mark.parametrize("metar, sknt, vsby, thunder", [
    ("KATL 101552Z 18008KT 10SM FEW040 30/20 A3001", "8.00", "10.00", 0),
    # Real Bronze ATL rows quoted in the review of PR #28 (wxcodes -TSRA BR, then M).
    ("KATL 090703Z COR 10015G25KT 6SM -TSRA BR OVC005CB 06/04 A2986 RMK AO2 PRESFR TSB00 OCNL LTGICCG "
     "VC NW TS VC NW MOV NE P0001 T00610044", "8.00", "10.00", 1),
    ("KATL 012052Z 32015G21KT 10SM CLR 09/M03 A3013 RMK AO2 SLP208 T00891028 53002", "8.00", "10.00", 0),
    # Regression: a NIL report or an unreadable body is unusable, not "no thunder".
    ("KATL 101552Z NIL", "M", "M", None),
    ("unparseable report", "8.00", "10.00", None),
    ("KATL 101552Z 18008KT 3SM -TSRA BR BKN020CB 25/22 A2995", "8.00", "3.00", 1),
    ("KATL 101552Z 18008KT 10SM VCTS SCT030CB 30/20 A3001", "8.00", "10.00", 1),
    ("KATL 101552Z 18008KT 10SM +TSRAGR OVC010CB 20/18 A2990", "8.00", "10.00", 1),
    ("KATL 101552Z 18008KT 10SM FEW040 30/20 A3001 RMK TSB12E30", "8.00", "10.00", 0),
    ("", "M", "", None),
])
def test_weather_codes_and_missing_values(spark, metar, sknt, vsby, thunder):
    t = utc(10, 16)
    observed = t - timedelta(minutes=8)
    inbound = flight("I", "DTW", "ATL", t, utc(10, 18), origin_metar=report(observed, metar, sknt, vsby),
                     hub_metar=report(observed, metar, sknt, vsby))
    out = flight("O", "ATL", "LGA", utc(10, 19, 30), utc(10, 21))
    row = run(spark, [connection("C", inbound, out)], [inbound, out])["C"]
    wind = None if sknt == "M" else 8.0
    vis = None if vsby in ("", "M") else float(vsby)
    for side in ("origin", "hub"):
        assert row[f"{side}_wx_age_min"] == 8.0
        assert (row[f"{side}_wx_wind_kt"], row[f"{side}_wx_visibility_mi"], row[f"{side}_wx_thunder"]) == (wind, vis, thunder)


def test_weather_age_limit_keeps_the_age(spark):
    t = utc(10, 16)
    at_limit = flight("I1", "DTW", "ATL", t, utc(10, 18), origin_metar=report(t - timedelta(minutes=AGE_LIMIT)))
    too_old = flight("I2", "DTW", "ATL", t, utc(10, 18), origin_metar=report(t - timedelta(minutes=AGE_LIMIT + 1)))
    out = flight("O", "ATL", "LGA", utc(10, 19, 30), utc(10, 21))
    rows = run(spark, [connection("C1", at_limit, out), connection("C2", too_old, out)], [at_limit, too_old, out])
    assert (rows["C1"].origin_wx_age_min, rows["C1"].origin_wx_wind_kt, rows["C1"].origin_wx_thunder) == (AGE_LIMIT, 8.0, 0)
    assert (rows["C2"].origin_wx_age_min, rows["C2"].origin_wx_wind_kt, rows["C2"].origin_wx_thunder) == (AGE_LIMIT + 1, None, None)
    assert (rows["C1"].hub_wx_age_min, rows["C1"].hub_wx_thunder) == (None, None)


def test_history_window_and_availability(spark):
    t = utc(10, 16)  # D = 10 July, window = 10 June .. 9 July.
    history = [
        # Route DTW-ATL arrivals.
        ("A_in", flight("A_in", "DTW", "ATL", utc(9, 8), utc(9, 10)), "arrival_delay", 20.0, utc(9, 10)),
        ("A_old", flight("A_old", "DTW", "ATL", datetime(2024, 6, 9, 8), datetime(2024, 6, 9, 10)),
         "arrival_delay", 999.0, datetime(2024, 6, 9, 10)),
        ("A_first", flight("A_first", "DTW", "ATL", datetime(2024, 6, 10, 8), datetime(2024, 6, 10, 10)),
         "arrival_delay", 10.0, datetime(2024, 6, 10, 10)),
        ("A_sameday", flight("A_sameday", "DTW", "ATL", utc(10, 6), utc(10, 8)), "arrival_delay", 500.0, utc(10, 8)),
        # Scheduled on 9 July, known on 10 July before T (counted) and at T (not counted).
        ("A_night", flight("A_night", "DTW", "ATL", utc(9, 23), utc(10, 1)), "arrival_delay", 30.0, utc(10, 15)),
        ("A_atT", flight("A_atT", "DTW", "ATL", utc(9, 22), utc(10, 0)), "arrival_delay", 700.0, t),
    ]
    departures = [
        flight("D14", "ATL", "BOS", utc(8, 19, 0), utc(8, 21)), flight("D15", "ATL", "BOS", utc(8, 19, 5), utc(8, 21)),
        flight("D_other", "ATL", "BOS", utc(8, 18, 0), utc(8, 20)),
    ]
    facts = [(fid, kind, value, None, available) for fid, _, kind, value, available in history]
    facts += [("D14", "departure", None, utc(8, 19, 14), utc(8, 19, 14)),
              ("D15", "departure", None, utc(8, 19, 20), utc(8, 19, 20)),
              ("D_other", "departure", None, utc(8, 19, 0), utc(8, 19, 0))]
    cancels = [flight(f"X{n}", "ATL", "LGA", utc(9, 7 + n), utc(9, 9 + n)) for n in range(3)]
    facts += [(f"X{n}", "cancellation_status", float(n == 0), None, utc(9, 9 + n) + timedelta(hours=24 - 9))
              for n in range(3)]
    # X2 becomes available at T exactly and is not counted.
    facts[-1] = ("X2", "cancellation_status", 1.0, None, t)

    inbound = flight("I", "DTW", "ATL", t, utc(10, 18))
    out = flight("O", "ATL", "LGA", utc(10, 19, 30), utc(10, 21))
    flights = [h[1] for h in history] + departures + cancels + [inbound, out]
    row = run(spark, [connection("C", inbound, out)], flights, facts)["C"]
    assert row.route_arr_delay_mean_30d == pytest.approx((20.0 + 10.0 + 30.0) / 3)
    assert row.hub_hour_dep_delay_rate_30d == pytest.approx(1 / 2)  # D14 on time, D15 late, D_other other hour
    assert row.route_cancel_rate_30d == pytest.approx(1 / 2)


def test_empty_history_gives_null_aggregates(spark):
    inbound = flight("I", "DTW", "ATL", utc(10, 16), utc(10, 18))
    out = flight("O", "ATL", "LGA", utc(10, 19, 30), utc(10, 21))
    row = run(spark, [connection("C", inbound, out)], [inbound, out])["C"]
    assert (row.route_arr_delay_mean_30d, row.hub_hour_dep_delay_rate_30d, row.route_cancel_rate_30d) == (None,) * 3


def test_duplicate_fact_versions_are_rejected(spark):
    inbound = flight("I", "DTW", "ATL", utc(10, 16), utc(10, 18))
    out = flight("O", "ATL", "LGA", utc(10, 19, 30), utc(10, 21))
    facts = [("I", "arrival_delay", 1.0, None, utc(10, 18)), ("I", "arrival_delay", 2.0, None, utc(10, 19))]
    with pytest.raises(ValueError, match="one version"):
        run(spark, [connection("C", inbound, out)], [inbound, out], facts)


def test_history_matches_a_naive_reference(spark):
    """Random facts around day boundaries: the decomposition equals a direct count."""
    rng = random.Random(7)
    start = datetime(2024, 7, 1)
    flights, facts = [], []
    for n in range(300):
        dep = start + timedelta(minutes=rng.randrange(0, 45 * 24 * 60))
        fid = f"H{n}"
        flights.append(flight(fid, "DTW", "ATL", dep, dep + timedelta(hours=2)))
        lag = timedelta(minutes=rng.choice([-30, 60, 600, 1500, 2900, 3 * 1440]))
        facts.append((fid, "arrival_delay", float(rng.randrange(-20, 120)), None, dep + lag))
    outs = flight("O", "ATL", "LGA", datetime(2024, 8, 20, 23, 50), datetime(2024, 8, 21, 2))
    pairs, inbound = [], []
    for n in range(25):
        t = datetime(2024, 7, 25) + timedelta(minutes=rng.randrange(0, 20 * 24 * 60))
        i = flight(f"I{n}", "DTW", "ATL", t, t + timedelta(hours=2))
        inbound.append(i)
        pairs.append(connection(f"C{n}", i, outs))
    rows = run(spark, pairs, flights + inbound + [outs], facts)

    by_id = {f[0]: f for f in flights}
    for n, i in enumerate(inbound):
        t, day = i[6], i[6].date()
        kept = [v for fid, _, v, _, avail in facts
                if day - timedelta(days=HISTORY_DAYS) <= by_id[fid][6].date() < day and avail < t]
        expected = sum(kept) / len(kept) if kept else None
        got = rows[f"C{n}"].route_arr_delay_mean_30d
        assert got == (pytest.approx(expected) if expected is not None else None), (n, t)


def test_requires_utc_session_and_threshold(spark):
    inbound = flight("I", "DTW", "ATL", utc(10, 16), utc(10, 18))
    out = flight("O", "ATL", "LGA", utc(10, 19, 30), utc(10, 21))
    with pytest.raises(ValueError, match="non-negative"):
        run(spark, [connection("C", inbound, out)], [inbound, out], age=None)
    spark.conf.set("spark.sql.session.timeZone", "Europe/Paris")
    try:
        with pytest.raises(ValueError, match="UTC"):
            run(spark, [connection("C", inbound, out)], [inbound, out])
    finally:
        spark.conf.set("spark.sql.session.timeZone", "UTC")
