"""Read-only access to the Gold tables of one run. Never opens a table for writing."""
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds
import yaml
from deltalake import DeltaTable

SCORES = "connection_scores"
ALERTS = "connection_alerts"
FEATURES = "connection_features"
CONNECTIONS = "silver_connections"
FLIGHTS = "silver_flights"
ALTERNATIVES = "silver_alternatives"
# Values known at decision time T, grouped as the detail view shows them. Labels (missed,
# in_arr_delay_min) are never in this list.
DECISION_FEATURES = [
    "sched_layover_min", "mct_min", "layover_margin_min", "same_carrier", "in_carrier", "out_carrier",
    "prev_leg_arrived", "prev_leg_arr_delay_min", "sched_turnaround_min",
    "route_arr_delay_mean_30d", "hub_hour_dep_delay_rate_30d", "route_cancel_rate_30d",
    "origin_wx_wind_kt", "origin_wx_visibility_mi", "origin_wx_thunder", "origin_wx_age_min",
    "hub_wx_wind_kt", "hub_wx_visibility_mi", "hub_wx_thunder", "hub_wx_age_min",
]
FEATURE_COLUMNS = ["connection_id", "in_origin", "out_dest", "in_carrier", "out_carrier", "layover_margin_min"]
TIME = "in_crs_dep_ts_utc"


class Store:
    def __init__(self, data_dir: Path, thresholds_file: Path):
        self.data_dir = Path(data_dir)
        self.config = yaml.safe_load(Path(thresholds_file).read_text())

    def table(self, name: str):
        """A Delta table at its latest snapshot, or a plain Parquet folder. None if absent."""
        path = self.data_dir / name
        if (path / "_delta_log").is_dir():
            return DeltaTable(str(path)).to_pyarrow_dataset()
        if path.is_dir():
            return ds.dataset(str(path), format="parquet")
        return None

    def present(self) -> list[str]:
        return [n for n in (SCORES, ALERTS, FEATURES, CONNECTIONS, FLIGHTS, ALTERNATIVES) if self.table(n) is not None]

    def scores(self, columns, expression=None):
        table = self.table(SCORES)
        if table is None:
            raise FileNotFoundError(f"{SCORES} not found in {self.data_dir}")
        result = table.to_table(columns=columns, filter=expression)
        index = result.schema.get_field_index(TIME)
        if index >= 0 and result.schema.field(index).type.tz is None:
            # Spark and Parquet writers may drop the zone; the contract is UTC.
            result = result.set_column(index, TIME, result[TIME].cast(pa.timestamp("us", "UTC")))
        return result

    def features_for(self, connection_ids):
        table = self.table(FEATURES)
        if table is None:
            return None
        return table.to_table(columns=FEATURE_COLUMNS, filter=pc.field("connection_id").isin(connection_ids))

    def flights_for(self, connection_ids):
        """{connection_id: (incoming, outgoing)} flight rows from the Silver slice, or None if absent."""
        links, flights = self.table(CONNECTIONS), self.table(FLIGHTS)
        if links is None or flights is None:
            return None
        pairs = links.to_table(columns=["connection_id", "in_flight_id", "out_flight_id"],
                               filter=pc.field("connection_id").isin(connection_ids)).to_pylist()
        wanted = {f for row in pairs for f in (row["in_flight_id"], row["out_flight_id"])}
        rows = {r["flight_id"]: r for r in flights.to_table(filter=pc.field("flight_id").isin(list(wanted))).to_pylist()}
        return {row["connection_id"]: (rows.get(row["in_flight_id"]), rows.get(row["out_flight_id"])) for row in pairs}

    def decision_features(self, connection_id):
        """Whitelisted decision-time features of one connection, or None if the table or row is absent."""
        table = self.table(FEATURES)
        if table is None:
            return None
        columns = [c for c in DECISION_FEATURES if c in table.schema.names]
        rows = table.to_table(columns=columns, filter=pc.field("connection_id") == connection_id).to_pylist()
        return rows[0] if rows else None

    def alternatives_for(self, connection_id):
        """Candidate later flights on the same route, by scheduled departure. None if the slice is absent."""
        table = self.table(ALTERNATIVES)
        if table is None:
            return None
        rows = table.to_table(filter=pc.field("connection_id") == connection_id).to_pylist()
        return sorted(rows, key=lambda r: (r["crs_dep_ts_utc"], r["flight_id"]))

    def columns(self, name: str, columns):
        """Whole-table read of some columns of an optional table; None if the table is absent."""
        table = self.table(name)
        if table is None:
            return None
        return table.to_table(columns=[c for c in columns if c in table.schema.names])
