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


class HubSummary(BaseModel):
    hub: str
    scored: int
    high: int
    medium: int
    low: int
    high_rate: float  # share of scored connections at or above the alert threshold: predicted, not observed
    alerts: int
    mean_route_arr_delay_min: float | None  # mean of the 30-day route delay known at decision time
    mean_hub_dep_late_rate: float | None  # mean of the 30-day late-departure rate known at decision time


class HubPage(BaseModel):
    as_of: datetime
    day: str
    window_start: datetime | None
    window_end: datetime | None
    alerts_source: Literal["alerts", "scores"]
    hubs: list[HubSummary]


class ConnectionDetail(ConnectionItem):
    # Decision-time feature values (never labels). Null means "donnée indisponible".
    features: dict[str, float | int | str | None] = {}


class Alternative(BaseModel):
    flight_id: str
    airline: str | None = None
    number: str | None = None
    origin: str | None = None
    dest: str | None = None
    scheduled_departure: datetime | None = None
    scheduled_arrival: datetime | None = None


class AlternativesPage(BaseModel):
    connection_id: str
    availability_verified: Literal[False] = False  # no seat data exists in the sources
    source_available: bool
    total: int
    items: list[Alternative]
    next_offset: int | None


class ImportanceFamily(BaseModel):
    key: str
    label: str
    share: float


class Importance(BaseModel):
    run_id: str
    model_version: int
    label: str
    source: str
    families: list[ImportanceFamily]


class Validation(BaseModel):
    run_id: str
    model_version: int
    threshold: float
    precision: float
    recall: float
    period: str
    source: str


class ConnectionPage(BaseModel):
    as_of: datetime
    total: int
    items: list[ConnectionItem]
    next_cursor: str | None
