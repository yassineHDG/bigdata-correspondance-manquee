"""FastAPI app. GET only: the API never loads the model and never re-scores."""
import base64
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import pyarrow.compute as pc
from fastapi import FastAPI, HTTPException, Query

from api.levels import HIGH_MIN, MEDIUM_MIN, level_of, score_range
from api.schemas import ConnectionItem, ConnectionPage, Flight, Meta
from api.store import SCORES, TIME, Store

ROOT = Path(__file__).resolve().parents[1]
MAX_LIMIT = 200
Level = Literal["high", "medium", "low"]


def as_flight(row) -> Flight | None:
    if row is None:
        return None
    utc = lambda value: value.replace(tzinfo=timezone.utc) if value is not None and value.tzinfo is None else value
    return Flight(airline=row.get("reporting_airline"), number=row.get("flight_number"), origin=row.get("origin"),
                  dest=row.get("dest"), scheduled_departure=utc(row.get("crs_dep_ts_utc")),
                  scheduled_arrival=utc(row.get("crs_arr_ts_utc")))


def create_app(data_dir: Path | None = None) -> FastAPI:
    store = Store(data_dir or os.environ.get("VOLS_API_DATA_DIR", ROOT / "data" / "api"),
                  ROOT / "config" / "thresholds.yaml")
    high_min = float(store.config["threshold"])
    app = FastAPI(title="Vols - API de lecture", version="1", docs_url="/api/docs", openapi_url="/api/openapi.json")

    def load():
        try:
            return store.scores(["connection_id", "hub", TIME, "score", "decision", "run_id", "model_version", "threshold"])
        except FileNotFoundError as error:
            raise HTTPException(503, str(error))

    @app.get("/api/v1/meta", response_model=Meta)
    def meta():
        table = load()
        times = pc.min_max(table[TIME]).as_py() if table.num_rows else {"min": None, "max": None}
        runs = sorted(set(table["run_id"].to_pylist()))
        thresholds = sorted(set(table["threshold"].to_pylist()))
        return Meta(
            run_id=store.config["run_id"], model_version=store.config["model_version"], threshold=high_min,
            medium_min=MEDIUM_MIN, tables_present=store.present(), scores_rows=table.num_rows,
            decision_time_min=times["min"], decision_time_max=times["max"],
            hubs=sorted(set(table["hub"].to_pylist())),
            consistent=runs in ([], [store.config["run_id"]]) and thresholds in ([], [high_min]),
        )

    @app.get("/api/v1/connections", response_model=ConnectionPage)
    def connections(
        hub: str | None = None,
        level: Level | None = None,
        as_of: datetime | None = Query(None, description="Replay clock (UTC). Default: latest decision time."),
        limit: int = Query(50, ge=1, le=MAX_LIMIT),
        cursor: str | None = None,
    ):
        table = load()
        if as_of is None:
            as_of = pc.max(table[TIME]).as_py() if table.num_rows else datetime.now(timezone.utc)
        if as_of.tzinfo is None:
            as_of = as_of.replace(tzinfo=timezone.utc)
        frame = table.to_pandas()
        frame = frame[frame[TIME] <= as_of].drop_duplicates("connection_id")
        if hub:
            frame = frame[frame["hub"] == hub]
        if level:
            low, high = score_range(level, high_min)
            frame = frame[(frame["score"] >= low) & (True if high is None else frame["score"] < high)]
        frame = frame.sort_values(["score", "connection_id"], ascending=[False, True])
        total = len(frame)
        if cursor:
            try:
                last_score, last_id = json.loads(base64.urlsafe_b64decode(cursor))
            except Exception:
                raise HTTPException(422, "Invalid cursor")
            frame = frame[(frame["score"] < last_score) | ((frame["score"] == last_score) & (frame["connection_id"] > last_id))]
        page = frame.head(limit)
        more = len(frame) > limit
        details = {}
        features = store.features_for(page["connection_id"].tolist()) if len(page) else None
        if features is not None:
            details = {row["connection_id"]: row for row in features.to_pylist()}
        flights = store.flights_for(page["connection_id"].tolist()) if len(page) else None
        items = []
        for row in page.itertuples():
            extra = details.get(row.connection_id, {})
            items.append(ConnectionItem(
                connection_id=row.connection_id, hub=row.hub, decision_time=getattr(row, TIME), score=row.score,
                level=level_of(row.score, high_min), alert=bool(row.decision == 1),
                in_origin=extra.get("in_origin"), out_dest=extra.get("out_dest"),
                in_carrier=extra.get("in_carrier"), out_carrier=extra.get("out_carrier"),
                layover_margin_min=extra.get("layover_margin_min"),
                **(dict(zip(("in_flight", "out_flight"), map(as_flight, flights[row.connection_id])))
                   if flights and row.connection_id in flights else {}),
            ))
        nxt = None
        if more and items:
            nxt = base64.urlsafe_b64encode(json.dumps([items[-1].score, items[-1].connection_id]).encode()).decode()
        return ConnectionPage(as_of=as_of, total=total, items=items, next_cursor=nxt)

    return app


app = create_app()
