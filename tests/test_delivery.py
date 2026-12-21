"""Pure ETA and opening-hours tests (no database)."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from app.core.config import CommerceSettings
from app.services.availability import is_accepting_orders, is_within_hours
from app.services.delivery import (Destination, EtaBasis, estimate, haversine_km,
                                   travel_minutes)

IST = ZoneInfo("Asia/Kolkata")
SETTINGS = CommerceSettings(_env_file=None)


def ist(hour, minute=0):
    return datetime(2026, 12, 22, hour, minute, tzinfo=IST)


def test_haversine():
    assert haversine_km(18.5, 73.8, 18.5, 73.8) == 0
    assert haversine_km(0, 0, 1, 0) == pytest.approx(111.195, abs=0.01)
    bengaluru_mumbai = haversine_km(12.9767936, 77.5900820, 19.03642, 72.85947)
    assert 840 < bengaluru_mumbai < 850


def test_travel_time_and_eta():
    assert travel_minutes(0, 25) == 0
    assert travel_minutes(25, 25) == 60
    assert travel_minutes(1, 25) == 3  # 2.4 rounds up.
    one_degree = estimate(0, 0, Destination(EtaBasis.EXPLICIT, 1, 0), SETTINGS)
    assert one_degree.distance_km == pytest.approx(111.195 * 1.25, abs=0.01)
    assert one_degree.travel_minutes == 334
    assert one_degree.eta_minutes(20) == 354
    assert estimate(0, 0, Destination(EtaBasis.UNAVAILABLE), SETTINGS) is None


@pytest.mark.parametrize("hours, now, expected", [
    ("10:00-23:00", ist(9, 59), False), ("10:00-23:00", ist(10), True),
    ("10:00-23:00", ist(22, 59), True), ("10:00-23:00", ist(23), False),
    ("18:00-02:00", ist(17, 59), False), ("18:00-02:00", ist(18), True),
    ("18:00-02:00", ist(23), True), ("18:00-02:00", ist(1), True),
    ("18:00-02:00", ist(2), False), ("18:00-02:00", ist(3), False),
    ("garbage", ist(12), False), ("10:00-10:00", ist(10), False),
])
def test_opening_hours(hours, now, expected):
    assert is_within_hours(hours, now) is expected


def test_uses_kolkata_time_whatever_the_input_zone():
    # 17:30 UTC is 23:00 IST, after closing; 04:30 UTC is 10:00 IST.
    assert not is_within_hours("10:00-23:00", datetime(2026, 1, 1, 17, 30, tzinfo=timezone.utc))
    assert is_within_hours("10:00-23:00", datetime(2026, 1, 1, 4, 30, tzinfo=timezone.utc))
    with pytest.raises(ValueError):
        is_within_hours("10:00-23:00", datetime(2026, 1, 1, 12))


def test_is_open_flag_overrides_hours():
    class Closed:
        is_open = False
        open_hours = "10:00-23:00"

    assert not is_accepting_orders(Closed(), ist(12))
