"""Resolve BTS local clock fields using airport time zones and reported offsets."""

from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


@lru_cache(maxsize=None)
def airport_zone(name):
    return ZoneInfo(name)


def local_clock(value):
    if not value or not value.isascii() or not value.isdigit():
        return None
    hour, minute = divmod(int(value), 100)
    if (hour, minute) == (24, 0):
        return 0, 0, 1
    if hour < 24 and minute < 60:
        return hour, minute, 0
    return None


def utc_candidates(day, clock, zone):
    hour, minute, next_day = clock
    wall = datetime.combine(day + timedelta(days=next_day), datetime.min.time()).replace(
        hour=hour, minute=minute
    )
    instants = set()
    for fold in (0, 1):
        instant = wall.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc)
        if instant.astimezone(zone).replace(tzinfo=None) == wall:
            instants.add(instant)
    return instants


def matches_clock(instant, zone, clock):
    local = instant.astimezone(zone)
    return clock is not None and (local.hour, local.minute) == clock[:2]


def resolve_flight_times(
    flight_date, scheduled_departure, scheduled_arrival, scheduled_elapsed,
    actual_departure, actual_arrival, departure_delay, arrival_delay, diverted_arrival_delay,
    cancelled, diverted, reached_destination, origin_tz, destination_tz,
):
    """Return UTC instants, leaving unresolved actual timestamps null."""
    empty = (None, None, None, None)
    dep_clock = local_clock(scheduled_departure)
    arr_clock = local_clock(scheduled_arrival)
    if not flight_date or not dep_clock or not arr_clock or not scheduled_elapsed or scheduled_elapsed < 0:
        return empty
    try:
        day = date.fromisoformat(flight_date)
        origin, destination = airport_zone(origin_tz), airport_zone(destination_tz)
    except (TypeError, ValueError, ZoneInfoNotFoundError):
        return empty

    elapsed = timedelta(minutes=scheduled_elapsed)
    scheduled = [
        (departure, departure + elapsed)
        for departure in utc_candidates(day, dep_clock, origin)
        if matches_clock(departure + elapsed, destination, arr_clock)
    ]
    if len(scheduled) != 1:
        return empty
    departure, arrival = scheduled[0]
    if cancelled:
        return departure, arrival, None, None

    dep = actual_instant(departure, departure_delay, actual_departure, origin)
    if diverted:
        # BTS reports a separate arrival delay for diversions that reached Dest.
        arr = (
            arrival + timedelta(minutes=diverted_arrival_delay)
            if reached_destination and diverted_arrival_delay is not None
            else None
        )
    else:
        arr = actual_instant(arrival, arrival_delay, actual_arrival, destination)
    return departure, arrival, dep, arr


def actual_instant(scheduled, delay, raw_clock, zone):
    if delay is None:
        return None
    instant = scheduled + timedelta(minutes=delay)
    return instant if matches_clock(instant, zone, local_clock(raw_clock)) else None