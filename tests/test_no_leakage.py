"""Complication 2: the model never reads a denied or undeclared column."""

import pytest

from src.ml.feature_policy import LeakageError, check_features, load_policy
from src.common.schemas import CONNECTION_FEATURES_SCHEMA, GOLD_CONNECTION_FEATURES_SCHEMA
from src.ml.feature_set import FEATURE_COLUMNS, LABEL_COLUMN

KEYS = {"connection_id", "in_crs_dep_ts_utc"}


def test_policy_doc_has_both_lists():
    allowed, denied = load_policy()
    assert allowed, "allow list is empty"
    assert denied, "deny list is empty"


def test_feature_set_respects_policy():
    check_features(FEATURE_COLUMNS)


def test_label_is_not_a_feature():
    assert LABEL_COLUMN not in FEATURE_COLUMNS
    _, denied = load_policy()
    assert LABEL_COLUMN in denied


def test_cdc_forbidden_columns_are_denied():
    # Columns named as forbidden in CDC section 5, complication 2.
    _, denied = load_policy()
    for column in ["in_arr_delay_min", "in_arr_time", "out_dep_delay_min"]:
        assert column in denied


def test_denied_column_is_rejected():
    with pytest.raises(LeakageError, match="denied"):
        check_features(FEATURE_COLUMNS + ["in_arr_delay_min"])


def test_undeclared_column_is_rejected():
    with pytest.raises(LeakageError, match="not declared"):
        check_features(FEATURE_COLUMNS + ["new_feature_without_doc"])


def test_shared_feature_schema_matches_the_allow_list():
    # Every computed column is a key or an allowed feature, and the reverse.
    allowed, denied = load_policy()
    computed = {field.name for field in CONNECTION_FEATURES_SCHEMA} - KEYS
    assert computed == set(allowed)
    assert set(FEATURE_COLUMNS) == computed
    assert not computed & set(denied)


def test_gold_only_adds_targets_and_split_to_the_features():
    extra = {field.name for field in GOLD_CONNECTION_FEATURES_SCHEMA} - {f.name for f in CONNECTION_FEATURES_SCHEMA}
    assert extra == {"missed", "in_arr_delay_min", "split", "year", "month"}
    assert not extra & set(FEATURE_COLUMNS)
