"""Whether a restaurant can take orders at a given moment (Asia/Kolkata).

The current time is always passed in, so results never depend on the host's timezone.
"""
import re
from datetime import datetime, time
from zoneinfo import ZoneInfo

from app.models import Restaurant

RESTAURANT_TIMEZONE = ZoneInfo("Asia/Kolkata")
_HOURS = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)-([01]\d|2[0-3]):([0-5]\d)$")


def is_within_hours(open_hours: str, now: datetime) -> bool:
    """Opening time is inclusive, closing time exclusive. Unreadable hours mean closed."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    match = _HOURS.match(open_hours)
    if match is None:
        return False
    start_h, start_m, end_h, end_m = map(int, match.groups())
    start, end = time(start_h, start_m), time(end_h, end_m)
    current = now.astimezone(RESTAURANT_TIMEZONE).time()
    if start < end:
        return start <= current < end
    if start > end:  # Crosses midnight, e.g. 18:00-02:00.
        return current >= start or current < end
    return False  # Equal times are ambiguous, so fail closed.


def is_accepting_orders(restaurant: Restaurant, now: datetime) -> bool:
    return restaurant.is_open and is_within_hours(restaurant.open_hours, now)
