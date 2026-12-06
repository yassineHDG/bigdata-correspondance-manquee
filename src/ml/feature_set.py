"""Columns used by the GBT pipeline. Every name must be in the allow list."""

CATEGORICAL_FEATURES = [
    "in_carrier",
    "out_carrier",
    "hub",
    "in_origin",
    "out_dest",
]

NUMERIC_FEATURES = [
    "sched_layover_min",
    "mct_min",
    "layover_margin_min",
    "in_crs_dep_hour_local",
    "in_crs_arr_hour_local",
    "out_crs_dep_hour_local",
    "day_of_week",
    "same_carrier",
    "in_distance",
    "out_distance",
    "prev_leg_arrived",
    "prev_leg_arr_delay_min",
    "sched_turnaround_min",
    "route_arr_delay_mean_30d",
    "hub_hour_dep_delay_rate_30d",
    "route_cancel_rate_30d",
    "origin_wx_wind_kt",
    "origin_wx_visibility_mi",
    "origin_wx_thunder",
    "hub_wx_wind_kt",
    "hub_wx_visibility_mi",
    "hub_wx_thunder",
    "origin_wx_age_min",
    "hub_wx_age_min",
]

FEATURE_COLUMNS = CATEGORICAL_FEATURES + NUMERIC_FEATURES

LABEL_COLUMN = "missed"
