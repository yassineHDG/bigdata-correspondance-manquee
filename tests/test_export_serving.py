from pathlib import Path

import pandas as pd
import pytest

from src.analytics.export_serving import daily_hub_risk

SAMPLE = Path(__file__).resolve().parents[1] / "data/sample-gold/ml_connection_features"


def test_daily_rate_excludes_unlabelled_pairs():
    gold = pd.DataFrame({
        "in_crs_dep_ts_utc": pd.to_datetime(["2024-11-01 08:00", "2024-11-01 09:00", "2024-11-01 10:00", "2024-11-02 08:00"]),
        "hub": "ATL", "split": "test", "missed": [1.0, 0.0, None, None],
    })
    out = daily_hub_risk(gold).set_index(["day"])
    first = out.loc[pd.Timestamp("2024-11-01").date()]
    assert (first["pairs"], first["labelled_pairs"], first["missed_pairs"], first["missed_rate"]) == (3, 2, 1, 0.5)
    assert pd.isna(out.loc[pd.Timestamp("2024-11-02").date()]["missed_rate"])


@pytest.mark.skipif(not SAMPLE.exists(), reason="frozen Gold sample absent")
def test_sample_matches_the_manifest_totals():
    out = daily_hub_risk(pd.read_parquet(SAMPLE))
    assert out["pairs"].sum() == 5000
    assert out["missed_pairs"].sum() == 162
