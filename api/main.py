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
from api.schemas import (Alternative, AlternativesPage, ConnectionDetail, ConnectionItem, ConnectionPage, Flight,
                         Importance, Meta)
from api.store import SCORES, TIME, Store

ROOT = Path(__file__).resolve().parents[1]
MAX_LIMIT = 200
Level = Literal["high", "medium", "low"]


def as_utc(value):
    return value.replace(tzinfo=timezone.utc) if value is not None and value.tzinfo is None else value


def as_flight(row) -> Flight | None:
    if row is None:
        return None
    return Flight(airline=row.get("reporting_airline"), number=row.get("flight_number"), origin=row.get("origin"),
                  dest=row.get("dest"), scheduled_departure=as_utc(row.get("crs_dep_ts_utc")),
                  scheduled_arrival=as_utc(row.get("crs_arr_ts_utc")))


def to_item(row, extra: dict, flights, high_min: float) -> ConnectionItem:
    in_flight, out_flight = map(as_flight, flights) if flights else (None, None)
    return ConnectionItem(
        connection_id=row.connection_id, hub=row.hub, decision_time=getattr(row, TIME), score=row.score,
        level=level_of(row.score, high_min), alert=bool(row.decision == 1),
        in_origin=extra.get("in_origin"), out_dest=extra.get("out_dest"),
        in_carrier=extra.get("in_carrier"), out_carrier=extra.get("out_carrier"),
        layover_margin_min=extra.get("layover_margin_min"), in_flight=in_flight, out_flight=out_flight)


def create_app(data_dir: Path | None = None, importance_file: Path | None = None) -> FastAPI:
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
        items = [to_item(row, details.get(row.connection_id, {}), (flights or {}).get(row.connection_id), high_min)
                 for row in page.itertuples()]
        nxt = None
        if more and items:
            nxt = base64.urlsafe_b64encode(json.dumps([items[-1].score, items[-1].connection_id]).encode()).decode()
        return ConnectionPage(as_of=as_of, total=total, items=items, next_cursor=nxt)

    def one_connection(connection_id: str):
        table = store.scores(["connection_id", "hub", TIME, "score", "decision"], pc.field("connection_id") == connection_id) \
            if store.table(SCORES) is not None else None
        if table is None:
            raise HTTPException(503, "connection_scores not found")
        if not table.num_rows:
            raise HTTPException(404, "Unknown connection")
        return next(table.to_pandas().drop_duplicates("connection_id").itertuples())

    @app.get("/api/v1/connections/{connection_id}", response_model=ConnectionDetail)
    def connection(connection_id: str):
        row = one_connection(connection_id)
        features = store.features_for([connection_id])
        extra = features.to_pylist()[0] if features is not None and features.num_rows else {}
        item = to_item(row, extra, (store.flights_for([connection_id]) or {}).get(connection_id), high_min)
        return ConnectionDetail(**item.model_dump(), features=store.decision_features(connection_id) or {})

    @app.get("/api/v1/connections/{connection_id}/alternatives", response_model=AlternativesPage)
    def alternatives(connection_id: str, limit: int = Query(7, ge=1, le=50), offset: int = Query(0, ge=0)):
        one_connection(connection_id)
        rows = store.alternatives_for(connection_id)
        available = rows is not None
        rows = rows or []
        items = [Alternative(
            flight_id=r["flight_id"], airline=r.get("reporting_airline"), number=r.get("flight_number"),
            origin=r.get("origin"), dest=r.get("dest"), scheduled_departure=as_utc(r.get("crs_dep_ts_utc")),
            scheduled_arrival=as_utc(r.get("crs_arr_ts_utc"))) for r in rows[offset:offset + limit]]
        more = offset + limit < len(rows)
        return AlternativesPage(connection_id=connection_id, source_available=available, total=len(rows), items=items,
                                next_offset=offset + limit if more else None)

    @app.get("/api/v1/model/importance", response_model=Importance)
    def importance():
        path = importance_file or ROOT / "config" / "model_importance_v1.json"
        if not Path(path).is_file():
            raise HTTPException(404, "No model importance export")
        return Importance(**json.loads(Path(path).read_text(encoding="utf-8")))

    return app


app = create_app()
