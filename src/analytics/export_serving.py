"""Load small Gold aggregates into the Postgres database that Superset reads.

Superset cannot read Delta, so only aggregates go through here, never the Gold itself.
"""
import argparse
import os
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine

DEFAULT_URL = "postgresql+psycopg://vols:vols@127.0.0.1:5433/vols"


def daily_hub_risk(gold):
    """Missed-connection rate per hub and UTC decision day (unlabelled pairs excluded)."""
    day = gold["in_crs_dep_ts_utc"].dt.date.rename("day")
    grouped = gold.groupby([day, "hub", "split"])["missed"]
    out = grouped.agg(pairs="size", labelled_pairs="count", missed_pairs="sum").reset_index()
    out["missed_rate"] = out["missed_pairs"] / out["labelled_pairs"].where(out["labelled_pairs"] > 0)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path, required=True,
                        help="Parquet file or folder of ml_connection_features (the 5,000-row sample or a Gold export)")
    parser.add_argument("--cube", type=Path, help="folder holding risk_cube/ written by src.analytics.cube")
    parser.add_argument("--url", default=os.environ.get("SERVING_DB_URL", DEFAULT_URL))
    args = parser.parse_args()
    engine = create_engine(args.url)
    tables = {"daily_hub_risk": daily_hub_risk(pd.read_parquet(args.gold))}
    if args.cube:
        tables["risk_cube"] = pd.read_parquet(args.cube / "risk_cube")
    for name, frame in tables.items():
        frame.to_sql(name, engine, if_exists="replace", index=False)
        print(f"{name}: {len(frame)} rows", flush=True)


if __name__ == "__main__":
    main()
