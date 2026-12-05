"""The ten toy cases from docs/definition-correspondance.md §4."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from src.lakehouse.label import is_admissible, missed_label


ATL = ZoneInfo("America/New_York")


def july(hour, minute, *, day=1):
    """J is 1 July 2024 in Atlanta; day=2 gives J+1."""
    return datetime(2024, 7, day, hour, minute, tzinfo=ATL)


@pytest.mark.parametrize(
    "scheduled, actual, cancelled, admissible, expected_label",
    [
        pytest.param(
            (july(10, 0), july(10, 45)), (july(10, 0), july(10, 45)),
            (False, False), True, 0, id="01-mct-inclusive",
        ),
        pytest.param(
            (july(18, 30), july(22, 30)), (july(18, 40), july(22, 30)),
            (False, False), True, 0, id="02-four-hours-crosses-utc-midnight",
        ),
        pytest.param(
            (july(22, 30), july(23, 30)), (july(23, 45), july(0, 29, day=2)),
            (False, False), True, 1, id="03-short-margin-after-local-midnight",
        ),
        pytest.param(
            (july(10, 0), july(11, 0)), (july(10, 15), None),
            (False, True), True, 1, id="04-outbound-cancelled",
        ),
        pytest.param(
            (july(10, 0), july(11, 0)), (july(11, 10), july(11, 0)),
            (False, False), True, 1, id="05-outbound-already-departed",
        ),
        pytest.param(
            (july(10, 0), july(11, 0)), (None, july(11, 0)),
            (True, False), True, None, id="06-inbound-cancelled-unlabelled",
        ),
        pytest.param(
            (july(23, 40), july(0, 40, day=2)), (None, None),
            (False, False), False, None, id="07-scheduled-local-midnight",
        ),
        pytest.param(
            (july(10, 0), july(10, 44)), (None, None),
            (False, False), False, None, id="08-scheduled-below-mct",
        ),
        pytest.param(
            (july(10, 0), july(14, 1)), (None, None),
            (False, False), False, None, id="09-scheduled-above-four-hours",
        ),
    ],
)
def test_documented_connection(scheduled, actual, cancelled, admissible, expected_label):
    assert is_admissible("ATL", "ATL", *scheduled, hub="ATL", hub_timezone=ATL) is admissible
    if admissible:
        inbound_cancelled, outbound_cancelled = cancelled
        assert missed_label(
            *actual, inbound_cancelled=inbound_cancelled, outbound_cancelled=outbound_cancelled
        ) == expected_label


def test_repeated_hour():
    scheduled_arrival = datetime(2024, 11, 3, 1, 15, tzinfo=ATL, fold=0)
    scheduled_departure = datetime(2024, 11, 3, 1, 15, tzinfo=ATL, fold=1)
    actual_arrival = datetime(2024, 11, 3, 1, 30, tzinfo=ATL, fold=0)
    actual_departure = datetime(2024, 11, 3, 1, 15, tzinfo=ATL, fold=1)

    assert scheduled_arrival.astimezone(timezone.utc) == datetime(2024, 11, 3, 5, 15, tzinfo=timezone.utc)
    assert scheduled_departure.astimezone(timezone.utc) == datetime(2024, 11, 3, 6, 15, tzinfo=timezone.utc)
    assert actual_arrival.astimezone(timezone.utc) == datetime(2024, 11, 3, 5, 30, tzinfo=timezone.utc)
    assert actual_departure.astimezone(timezone.utc) == datetime(2024, 11, 3, 6, 15, tzinfo=timezone.utc)

    assert is_admissible(
        "ATL", "ATL", scheduled_arrival, scheduled_departure, hub="ATL", hub_timezone=ATL
    )
    assert missed_label(actual_arrival, actual_departure) == 0