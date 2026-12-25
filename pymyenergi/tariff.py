"""The prices of a day, in one form for a fixed and a dynamic tariff.

myenergi stores a fixed tariff as a weekly schedule and sends a dynamic tariff
as a list of half hours. Neither has a timezone: the times are the wall clock of
the home. Prices are per half hour, and passed on as myenergi sends them, in
pence or cents per kWh.
"""

from collections.abc import Callable
from datetime import UTC
from datetime import date
from datetime import datetime
from datetime import time
from datetime import timedelta
from datetime import timezone as fixed_offset
from datetime import tzinfo
from typing import Any
from typing import NamedTuple

from .exceptions import MyenergiException
from .hub import _is_block
from .hub import _is_number

HALF_HOUR = timedelta(minutes=30)


class Price(NamedTuple):
    """The price of one half hour. The times have the UTC offset of that moment."""

    start: datetime
    end: datetime
    value: float


def _with_offset(moment: datetime) -> datetime:
    """The same moment with a fixed UTC offset.

    Python compares two times of one timezone by their wall clock, which is
    wrong in the hour that comes twice when the clock goes back.
    """
    return moment.astimezone(fixed_offset(moment.utcoffset() or timedelta(0)))


def _as_date(day: date | str) -> date:
    """A date, also when given as "YYYY-MM-DD" text."""
    return date.fromisoformat(day) if isinstance(day, str) else day


def _prices(
    day: date, timezone: tzinfo, price_at: Callable[[datetime], float | None]
) -> list[Price]:
    """The half hours of a day that have a price; price_at gets the wall clock time."""
    # Counted in UTC: a day has 23 or 25 hours when the clock changes
    start = datetime.combine(day, time(), timezone).astimezone(UTC)
    midnight = datetime.combine(day + timedelta(days=1), time(), timezone)
    prices = []
    while start < midnight:
        end = start + HALF_HOUR
        local_start = start.astimezone(timezone)
        value = price_at(local_start.replace(tzinfo=None, fold=0))
        if value is not None:
            prices.append(
                Price(
                    _with_offset(local_start),
                    _with_offset(end.astimezone(timezone)),
                    value,
                )
            )
        start = end
    return prices


def prices_from_schedules(
    schedules: list[dict[str, Any]] | None, day: date | str, timezone: tzinfo
) -> list[Price]:
    """The half-hour prices of a day from Hub.price_schedules().

    `day` is a date or a "YYYY-MM-DD" string.
    """
    day = _as_date(day)
    if schedules is None:
        schedules = []
    if not isinstance(schedules, list):
        raise MyenergiException("Price schedules are not a list")
    # myenergi counts Sunday as 0
    weekday = day.isoweekday() % 7
    bands = []
    for schedule in schedules:
        if _is_block(schedule) and weekday in schedule["days"]:
            bands = schedule["tariffs"]
            break

    def price_at(when: datetime) -> float | None:
        minute = when.hour * 60 + when.minute
        for band in bands:
            if band["fromMinutes"] <= minute < band["toMinutes"]:
                return band["price"]
        return None

    return _prices(day, timezone, price_at)


def prices_from_intervals(reply: Any, day: date | str, timezone: tzinfo) -> list[Price]:
    """The half-hour prices of a day from the reply of Hub.price_intervals().

    `day` is a date or a "YYYY-MM-DD" string.
    """
    day = _as_date(day)
    # Hub.price_intervals() gives {} when there is no reply
    if reply is None or reply == {}:
        return []
    if not isinstance(reply, dict) or "energyPrices" not in reply:
        raise MyenergiException("Reply without energyPrices")
    rows = reply["energyPrices"]
    if rows is None:
        return []
    if not isinstance(rows, list):
        raise MyenergiException("energyPrices is not a list")
    values: dict[datetime, float] = {}
    for interval in rows:
        try:
            start = datetime.fromisoformat(interval["validFrom"])
        except (KeyError, TypeError, ValueError):
            continue
        value = interval.get("valueWithVAT")
        if _is_number(value):
            values.setdefault(start.replace(tzinfo=None), value)
    return _prices(day, timezone, values.get)
