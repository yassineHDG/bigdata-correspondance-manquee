"""Public interface for the point-in-time features shared by batch and streaming."""

from pyspark.sql import DataFrame, Window, functions as F

from src.common.schemas import CONNECTION_FEATURES_SCHEMA

MCT_MIN = 45  # Domestic V1 rule, docs/definition-correspondance.md section 2.
HISTORY_DAYS = 30
LATE_DEPARTURE_MIN = 15  # BTS DepDel15.
# METAR age limit agreed by B on the Silver 2024 measure (PR #28): routine reports
# are hourly, so 90 min tolerates one missing report; it drops 0.12 % of origin
# reports and 0.048 % of hub reports. Pass it as max_metar_age_min on both paths.
MAX_METAR_AGE_MIN = 90.0

# Present weather groups of a METAR body (WMO code table 4678).
_WEATHER_GROUP = (
    r"^(\+|-|VC)?(MI|PR|BC|DR|BL|SH|TS|FZ)*"
    r"(DZ|RA|SN|SG|IC|PL|GR|GS|UP|BR|FG|FU|VA|DU|SA|HZ|PY|PO|SQ|FC|SS|DS)*$"
)
_HEADER = r"^((METAR|SPECI)\s)?[A-Z][A-Z0-9]{3}\s[0-9]{6}Z(\s|$)"
_WIND_GROUP = r"(^|\s)([0-9]{3}|VRB)[0-9]{2,3}(G[0-9]{2,3})?(KT|MPS)(\s|$)"


def compute_connection_features(
    connections: DataFrame,
    flights: DataFrame,
    history_facts: DataFrame,
    *,
    max_metar_age_min: float,
) -> DataFrame:
    """Return one feature row per admissible connection using only facts known before T.

    Connections supply schedule fields and flight keys. Flights supply the scoped
    leg context, previous-flight references and latest METAR reports before T.
    History facts carry an explicit UTC availability time, including for cancellations.
    Both paths use the same inputs, METAR age limit and CONNECTION_FEATURES_SCHEMA.
    See docs/interface-features.md for the input projections and missing-value rules.
    """
    spark = connections.sparkSession
    if spark.conf.get("spark.sql.session.timeZone") != "UTC":
        raise ValueError("compute_connection_features requires spark.sql.session.timeZone=UTC")
    if max_metar_age_min is None or not max_metar_age_min >= 0:
        raise ValueError("max_metar_age_min must be a non-negative number")
    _check_unique_facts(history_facts)

    T = F.col("in_crs_dep_ts_utc")
    pairs = (
        connections.alias("c")
        .join(_leg(flights, "i"), F.col("c.in_flight_id") == F.col("i_flight_id"))
        .join(_leg(flights, "o"), F.col("c.out_flight_id") == F.col("o_flight_id"))
        .join(_leg(flights, "p"), F.col("i_prev_flight_id") == F.col("p_flight_id"), "left")
        .select("c.*", *(f"{p}_{n}" for p in "iop" for n in flights.columns))
        .withColumn("hub_day", F.to_date(F.from_utc_timestamp(T, F.col("o_origin_tz"))))
    )

    layover = _minutes(F.col("out_crs_dep_ts_utc"), F.col("in_crs_arr_ts_utc"))
    prev_arrived = F.col("p_arr_ts_utc").isNotNull() & (F.col("p_arr_ts_utc") < T)
    frame = pairs.select(
        "connection_id", "hub", "in_crs_dep_ts_utc", "hub_day",
        "in_crs_dep_ts_local", "i_origin", "i_dest", "o_origin", "o_dest", "o_crs_dep_ts_local",
        layover.alias("sched_layover_min"),
        F.lit(MCT_MIN).cast("int").alias("mct_min"),
        (layover - MCT_MIN).alias("layover_margin_min"),
        F.hour("in_crs_dep_ts_local").alias("in_crs_dep_hour_local"),
        F.hour("in_crs_arr_ts_local").alias("in_crs_arr_hour_local"),
        F.hour("out_crs_dep_ts_local").alias("out_crs_dep_hour_local"),
        ((F.dayofweek("in_crs_arr_ts_local") + 5) % 7 + 1).alias("day_of_week"),
        F.col("i_reporting_airline").alias("in_carrier"),
        F.col("o_reporting_airline").alias("out_carrier"),
        (F.col("i_reporting_airline") == F.col("o_reporting_airline")).cast("int").alias("same_carrier"),
        F.col("i_origin").alias("in_origin"),
        F.col("o_dest").alias("out_dest"),
        F.col("i_distance_mi").cast("double").alias("in_distance"),
        F.col("o_distance_mi").cast("double").alias("out_distance"),
        prev_arrived.cast("int").alias("prev_leg_arrived"),
        F.when(prev_arrived, F.col("p_arr_delay_min")).cast("double").alias("prev_leg_arr_delay_min"),
        _minutes(T, F.col("p_crs_arr_ts_utc")).alias("sched_turnaround_min"),
        *_weather("origin", F.col("i_origin_metar"), T, max_metar_age_min),
        *_weather("hub", F.col("i_hub_metar"), T, max_metar_age_min),
    )

    facts = history_facts.join(
        flights.select("flight_id", "origin", "dest", "origin_tz", "crs_dep_ts_utc", "crs_dep_ts_local"), "flight_id"
    ).withColumn("d", _day(F.to_date("crs_dep_ts_local"))).withColumn(
        "a", _day(F.to_date(F.from_utc_timestamp("available_at_utc", F.col("origin_tz"))))
    )
    arrivals = facts.where(F.col("fact") == "arrival_delay").where(F.col("value").isNotNull()).select(
        "origin", "dest", "d", "a", "available_at_utc", F.col("value").alias("num"), F.lit(1.0).alias("den")
    )
    departures = facts.where((F.col("fact") == "departure") & F.col("actual_at_utc").isNotNull()).select(
        F.col("origin").alias("hub"), F.hour("crs_dep_ts_local").alias("hour"), "d", "a", "available_at_utc",
        (_minutes(F.col("actual_at_utc"), F.col("crs_dep_ts_utc")) >= LATE_DEPARTURE_MIN).cast("double").alias("num"),
        F.lit(1.0).alias("den"),
    )
    cancellations = facts.where((F.col("fact") == "cancellation_status") & F.col("value").isNotNull()).select(
        "origin", "dest", "d", "a", "available_at_utc", F.col("value").alias("num"), F.lit(1.0).alias("den")
    )

    frame = _attach(frame, "route_arr_delay_mean_30d", arrivals, ["origin", "dest"],
                    {"origin": "i_origin", "dest": "i_dest"}, _day(F.to_date("in_crs_dep_ts_local")))
    frame = _attach(frame, "hub_hour_dep_delay_rate_30d", departures, ["hub", "hour"],
                    {"hub": "hub", "hour": F.hour("o_crs_dep_ts_local")}, _day(F.col("hub_day")))
    frame = _attach(frame, "route_cancel_rate_30d", cancellations, ["origin", "dest"],
                    {"origin": "o_origin", "dest": "o_dest"}, _day(F.col("hub_day")))

    return frame.select(*(F.col(f.name).cast(f.dataType).alias(f.name) for f in CONNECTION_FEATURES_SCHEMA))


def _leg(flights, prefix):
    return flights.select(*(F.col(name).alias(f"{prefix}_{name}") for name in flights.columns))


def _minutes(later, earlier):
    return (F.unix_micros(later) - F.unix_micros(earlier)) / F.lit(60_000_000.0)


def _day(date):
    return F.datediff(date, F.lit("1970-01-01").cast("date"))


def _check_unique_facts(history_facts):
    duplicated = history_facts.groupBy("flight_id", "fact").count().where(F.col("count") > 1).take(1)
    if duplicated:
        raise ValueError(f"history_facts must hold one version per flight and fact: {duplicated[0].asDict()}")


def _number(value):
    text = F.trim(value)
    return F.when(text.rlike(r"^[0-9]+(\.[0-9]+)?$"), text.cast("double"))


def _thunder(report):
    """1/0 from the present weather groups of the raw METAR body, null if unusable.

    IEM reports wxcodes as M both when the field is missing and when no weather
    is present, so the raw body before RMK is the only way to tell 0 from null.
    A NIL report or an unreadable body gives null, never 0.
    """
    body = F.trim(F.split(F.coalesce(report.getField("metar"), F.lit("")), r"\sRMK(\s|$)").getItem(0))
    groups = F.filter(F.split(body, r"\s+"), lambda g: g.rlike(_WEATHER_GROUP) & (F.length(g) >= 2))
    # A usable body has the station and time header and a wind group, and is not a NIL report.
    readable = body.rlike(_HEADER) & body.rlike(_WIND_GROUP) & ~body.rlike(r"(^|\s)NIL(\s|$)")
    return F.when(readable, F.exists(groups, lambda g: g.contains("TS")).cast("int"))


def _weather(side, report, decision, max_age):
    age = _minutes(decision, report.getField("observed_at_utc"))
    usable = report.isNotNull() & (age > 0) & (age <= F.lit(float(max_age)))
    return [
        F.when(usable, _number(report.getField("sknt"))).alias(f"{side}_wx_wind_kt"),
        F.when(usable, _number(report.getField("vsby"))).alias(f"{side}_wx_visibility_mi"),
        F.when(usable, _thunder(report)).alias(f"{side}_wx_thunder"),
        F.when(age > 0, age).alias(f"{side}_wx_age_min"),
    ]


def _attach(frame, name, facts, keys, request_keys, day):
    """Add a 30-day point-in-time ratio sum(num)/sum(den) per request.

    A fact counts for a request (key, T) if its flight was scheduled on one of the
    HISTORY_DAYS civil days before D, the local day of T, and if it was available
    strictly before T. The count is the rolling sum over the window, minus facts
    that only became available on day D or later, plus those available on day D
    before T. Each term is exact, which avoids a range join per pair.
    """
    requests = frame.select(
        *(F.col(c).alias(k) if isinstance(c, str) else c.alias(k) for k, c in request_keys.items()),
        day.alias("D"), F.col("in_crs_dep_ts_utc").alias("T"),
    ).distinct()
    days = requests.select(*keys, "D").distinct()

    daily = facts.groupBy(*keys, "d").agg(F.sum("num").alias("num"), F.sum("den").alias("den"))
    ordered = Window.partitionBy(*keys).orderBy("d").rangeBetween(-HISTORY_DAYS, -1)
    rolling = days.select(*keys, F.col("D").alias("d"), F.lit(0.0).alias("num"), F.lit(0.0).alias("den"),
                          F.lit(True).alias("is_request")).unionByName(
        daily.withColumn("is_request", F.lit(False))
    ).select(*keys, "d", "is_request", F.sum("num").over(ordered).alias("num"),
             F.sum("den").over(ordered).alias("den")).where("is_request").select(
        *keys, F.col("d").alias("D"), "num", "den")

    pending = facts.where(F.col("a") > F.col("d")).withColumn(
        "D", F.explode(F.sequence(F.col("d") + 1, F.least(F.col("d") + HISTORY_DAYS, F.col("a"))))
    )
    late = pending.groupBy(*keys, "D").agg(F.sum("num").alias("late_num"), F.sum("den").alias("late_den"))

    same_day = pending.where(F.col("a") == F.col("D")).select(
        *keys, "D", F.col("available_at_utc").alias("T"), "num", "den", F.lit(1).alias("order"))
    by_time = Window.partitionBy(*keys, "D").orderBy("T", "order").rowsBetween(Window.unboundedPreceding, 0)
    early = requests.select(*keys, "D", "T", F.lit(0.0).alias("num"), F.lit(0.0).alias("den"),
                            F.lit(0).alias("order")).unionByName(same_day).select(
        *keys, "D", "T", "order", F.sum("num").over(by_time).alias("early_num"),
        F.sum("den").over(by_time).alias("early_den")).where(F.col("order") == 0).drop("order")

    totals = requests.join(rolling, [*keys, "D"], "left").join(late, [*keys, "D"], "left").join(
        early, [*keys, "D", "T"], "left")
    zero = F.lit(0.0)
    num = (F.coalesce("num", zero) - F.coalesce("late_num", zero) + F.coalesce("early_num", zero))
    den = (F.coalesce("den", zero) - F.coalesce("late_den", zero) + F.coalesce("early_den", zero))
    ratios = totals.select(*(F.col(k).alias(f"_k_{k}") for k in keys), F.col("D").alias("_D"),
                           F.col("T").alias("_T"), F.when(den > 0, num / den).alias(name))

    joined = frame.withColumn("_D", day).withColumn("_T", F.col("in_crs_dep_ts_utc"))
    for key, column in request_keys.items():
        joined = joined.withColumn(f"_k_{key}", F.col(column) if isinstance(column, str) else column)
    on = ["_D", "_T", *(f"_k_{k}" for k in keys)]
    return joined.join(ratios, on, "left").select(*frame.columns, name)
