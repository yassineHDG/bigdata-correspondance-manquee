"""ML settings shared by training and evaluation.

The split months follow docs/contrat-donnees-ml.md. They are months of the
decision instant (scheduled departure of the inbound flight, UTC).
"""

DECISION_TS_COLUMN = "in_crs_dep_ts_utc"

SPLIT_MONTHS = {
    "train": [1, 2, 3, 4, 5, 6, 7, 8, 9],
    "valid": [10],
    "test": [11, 12],
}

# Regression target: real arrival delay of the inbound flight.
# It is a target only. It stays on the deny list as a feature.
REGRESSION_TARGET = "in_arr_delay_min"

# The threshold maximises recall on the validation set while keeping
# precision at or above this value (CDC complication 3). To be agreed
# with the team, it sets how many useless alerts operators accept.
MIN_PRECISION = 0.30

GBT_PARAMS = {"maxDepth": 5, "maxIter": 50, "stepSize": 0.1, "seed": 42}
