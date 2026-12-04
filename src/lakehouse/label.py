"""Pure V1 connection eligibility and missed-label rules for Silver."""

from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo


MIN_CONNECTION_TIME = timedelta(minutes=45)
MAX_SCHEDULED_LAYOVER = timedelta(hours=4)


def _to_utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None or value.utcoffset() is None:
        return None

    instant = value.astimezone(timezone.utc)
    # A wall time in a DST gap cannot be recovered from the UTC instant.
    if instant.astimezone(value.tzinfo).replace(tzinfo=None) != value.replace(tzinfo=None):
        return None
    return instant


def is_admissible(
    inbound_destination: str,
    outbound_origin: str,
    scheduled_arrival: Optional[datetime],
    scheduled_departure: Optional[datetime],
    *,
    hub: str,
    hub_timezone: ZoneInfo,
) -> bool:
    """Check a pair at a hub already selected by the perimeter.

    Silver supplies resolved timestamps (or None if unresolved). The hub's
    civil date controls eligibility; elapsed time is measured between instants.
    """
    if inbound_destination != hub or outbound_origin != hub:
        return False

    arrival = _to_utc(scheduled_arrival)
    departure = _to_utc(scheduled_departure)
    if arrival is None or departure is None:
        return False
    if arrival.astimezone(hub_timezone).date() != departure.astimezone(hub_timezone).date():
        return False

    return MIN_CONNECTION_TIME <= departure - arrival <= MAX_SCHEDULED_LAYOVER


def missed_label(
    actual_arrival: Optional[datetime],
    actual_departure: Optional[datetime],
    *,
    inbound_cancelled: bool = False,
    outbound_cancelled: bool = False,
) -> Optional[int]:
    """Label an admissible pair, given the inbound arrival at the hub."""
    if inbound_cancelled:
        return None
    arrival = _to_utc(actual_arrival)
    if arrival is None:
        return None
    if outbound_cancelled:
        return 1

    departure = _to_utc(actual_departure)
    if departure is None:
        return None

    # A departure before the inbound arrival also falls below the MCT.
    return int(departure - arrival < MIN_CONNECTION_TIME)