"""Complication 2: the model never reads a denied or undeclared column."""

import pytest

from src.ml.feature_policy import LeakageError, check_features, load_policy
from src.ml.feature_set import FEATURE_COLUMNS, LABEL_COLUMN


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
