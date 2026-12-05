"""Proposed Spark schemas for the shared feature output and Gold table."""

from pyspark.sql.types import (
    DoubleType,
    IntegerType,
    StringType,
    StructField,
    StructType,
    TimestampType,
)

GOLD_SCHEMA_VERSION = 1
GOLD_PARTITION_COLUMNS = ("year", "month", "hub")

CONNECTION_FEATURES_SCHEMA = StructType([
    StructField("connection_id", StringType(), False),
    StructField("hub", StringType(), False),
    StructField("in_crs_dep_ts_utc", TimestampType(), False),
    StructField("sched_layover_min", DoubleType(), False),
    StructField("mct_min", IntegerType(), False),
    StructField("layover_margin_min", DoubleType(), False),
    StructField("in_crs_dep_hour_local", IntegerType(), False),
    StructField("in_crs_arr_hour_local", IntegerType(), False),
    StructField("out_crs_dep_hour_local", IntegerType(), False),
    StructField("day_of_week", IntegerType(), False),
    StructField("in_carrier", StringType(), False),
    StructField("out_carrier", StringType(), False),
    StructField("same_carrier", IntegerType(), False),
    StructField("in_origin", StringType(), False),
    StructField("out_dest", StringType(), False),
    StructField("in_distance", DoubleType()),
    StructField("out_distance", DoubleType()),
    StructField("prev_leg_arrived", IntegerType(), False),
    StructField("prev_leg_arr_delay_min", DoubleType()),
    StructField("sched_turnaround_min", DoubleType()),
    StructField("route_arr_delay_mean_30d", DoubleType()),
    StructField("hub_hour_dep_delay_rate_30d", DoubleType()),
    StructField("route_cancel_rate_30d", DoubleType()),
    StructField("origin_wx_wind_kt", DoubleType()),
    StructField("origin_wx_visibility_mi", DoubleType()),
    StructField("origin_wx_thunder", IntegerType()),
    StructField("origin_wx_age_min", DoubleType()),
    StructField("hub_wx_wind_kt", DoubleType()),
    StructField("hub_wx_visibility_mi", DoubleType()),
    StructField("hub_wx_thunder", IntegerType()),
    StructField("hub_wx_age_min", DoubleType()),
])

GOLD_CONNECTION_FEATURES_SCHEMA = StructType([
    *CONNECTION_FEATURES_SCHEMA.fields,
    StructField("missed", IntegerType()),
    StructField("in_arr_delay_min", DoubleType()),
    StructField("split", StringType(), False),
    StructField("year", IntegerType(), False),
    StructField("month", IntegerType(), False),
])
