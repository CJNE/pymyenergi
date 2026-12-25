"""The prices of a day, in one form for a fixed and a dynamic tariff.

myenergi stores a fixed tariff as a weekly schedule and sends a dynamic tariff
as a list of half hours. Neither has a timezone: the times are the wall clock of
the home. Prices are passed on as myenergi sends them, in pence or cents per kWh.
"""

from datetime import UTC
from datetime import datetime
from datetime import time
from datetime import timedelta
from typing import NamedTuple

HALF_HOUR = timedelta(minutes=30)


class Price(NamedTuple):
    """The price of one half hour. The times have a timezone."""

    start: datetime
    end: datetime
    value: float


def _prices(day, timezone, price_at):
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
            prices.append(Price(local_start, end.astimezone(timezone), value))
        start = end
    return prices


def prices_from_schedules(schedules, day, timezone):
    """The half-hour prices of a day from Hub.price_schedules()."""
    # myenergi counts Sunday as 0
    weekday = day.isoweekday() % 7
    bands = []
    for schedule in schedules:
        if isinstance(schedule, dict) and weekday in (schedule.get("days") or []):
            bands = schedule.get("tariffs") or []
            break

    def price_at(when):
        minute = when.hour * 60 + when.minute
        for band in bands:
            if band.get("fromMinutes", 0) <= minute < band.get("toMinutes", 0):
                return band.get("price")
        return None

    return _prices(day, timezone, price_at)


def prices_from_intervals(intervals, day, timezone):
    """The half-hour prices of a day from the energyPrices of Hub.price_intervals()."""
    values = {}
    for interval in intervals:
        try:
            start = datetime.fromisoformat(interval["validFrom"])
        except (KeyError, TypeError, ValueError):
            continue
        values[start.replace(tzinfo=None)] = interval.get("valueWithVAT")
    return _prices(day, timezone, values.get)
