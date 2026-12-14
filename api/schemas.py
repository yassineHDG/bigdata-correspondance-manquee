from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class Meta(BaseModel):
    run_id: str
    model_version: int
    threshold: float
    medium_min: float
    tables_present: list[str]
    scores_rows: int
    decision_time_min: datetime | None
    decision_time_max: datetime | None
    hubs: list[str]
    consistent: bool  # every score row carries the configured run and threshold


class Flight(BaseModel):
    airline: str | None = None
    number: str | None = None
    origin: str | None = None
    dest: str | None = None
    scheduled_departure: datetime | None = None
    scheduled_arrival: datetime | None = None


class ConnectionItem(BaseModel):
    connection_id: str
    hub: str
    decision_time: datetime
    score: float
    level: Literal["high", "medium", "low"]
    alert: bool
    # From the features table when present; null means "donnée indisponible".
    in_origin: str | None = None
    out_dest: str | None = None
    in_carrier: str | None = None
    out_carrier: str | None = None
    layover_margin_min: float | None = None
    in_flight: Flight | None = None
    out_flight: Flight | None = None


class ConnectionPage(BaseModel):
    as_of: datetime
    total: int
    items: list[ConnectionItem]
    next_cursor: str | None
