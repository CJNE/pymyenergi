"""The half-hour prices of a day, from a saved schedule or a dynamic tariff."""

from datetime import date
from datetime import datetime
from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest

from pymyenergi.exceptions import MyenergiException
from pymyenergi.tariff import Price
from pymyenergi.tariff import prices_from_intervals
from pymyenergi.tariff import prices_from_schedules

AMSTERDAM = ZoneInfo("Europe/Amsterdam")
FRIDAY = date(2026, 12, 25)
SUNDAY = date(2026, 12, 27)
CLOCKS_FORWARD = date(2026, 3, 29)
CLOCKS_BACK = date(2026, 10, 25)

NIGHT_AND_DAY = [
    {"fromMinutes": 0, "toMinutes": 330, "price": 7.0},
    {"fromMinutes": 330, "toMinutes": 1440, "price": 27.0},
]
EVERY_DAY = [{"days": [0, 1, 2, 3, 4, 5, 6], "tariffs": NIGHT_AND_DAY}]


def intervals(day, count=48):
    """A day of a dynamic tariff as myenergi sends it: the price is the row number."""
    midnight = datetime.combine(day, datetime.min.time())
    return [
        {
            "validFrom": (midnight + timedelta(minutes=30 * row)).isoformat(),
            "valueWithVAT": float(row),
        }
        for row in range(count)
    ]


def reply(rows):
    """The reply of Hub.price_intervals()."""
    return {"energyPrices": rows, "currency": "cent"}


def test_schedule_gives_a_price_for_every_half_hour():
    """A saved schedule becomes 48 half hours with the timezone of the home."""
    prices = prices_from_schedules(EVERY_DAY, FRIDAY, AMSTERDAM)

    assert len(prices) == 48
    assert prices[0] == Price(
        datetime(2026, 12, 25, 0, 0, tzinfo=AMSTERDAM),
        datetime(2026, 12, 25, 0, 30, tzinfo=AMSTERDAM),
        7.0,
    )
    assert [price.value for price in prices[10:12]] == [7.0, 27.0]
    assert prices[-1].end == datetime(2026, 12, 26, tzinfo=AMSTERDAM)


def test_schedule_uses_the_day_of_the_week():
    """myenergi counts Sunday as 0; another day has the prices of its own block."""
    weekend = [{"fromMinutes": 0, "toMinutes": 1440, "price": 5}]
    schedules = [
        {"days": [0, 6], "tariffs": weekend},
        {"days": [1, 2, 3, 4, 5], "tariffs": NIGHT_AND_DAY},
    ]

    sunday = prices_from_schedules(schedules, SUNDAY, AMSTERDAM)
    friday = prices_from_schedules(schedules, FRIDAY, AMSTERDAM)

    assert {price.value for price in sunday} == {5}
    assert {price.value for price in friday} == {7.0, 27.0}


def test_schedule_without_the_day_has_no_prices():
    """A day that no block covers is empty."""
    schedules = [{"days": [1], "tariffs": NIGHT_AND_DAY}]

    assert prices_from_schedules(schedules, SUNDAY, AMSTERDAM) == []


@pytest.mark.parametrize(
    "schedules",
    [
        [None],
        [{"tariffs": NIGHT_AND_DAY}],
        [{"days": [5]}],
        [{"days": [5], "tariffs": [{"fromMinutes": 0, "toMinutes": 1440}]}],
        [{"days": [5], "tariffs": [{"price": 7}]}],
        [{"days": [5], "tariffs": [None]}],
        [{"days": 5, "tariffs": NIGHT_AND_DAY}],
        [{"days": [5], "tariffs": [{**NIGHT_AND_DAY[0], "price": "7"}]}],
    ],
)
def test_malformed_schedule_has_no_prices(schedules):
    """A block with something missing is skipped instead of raising."""
    assert prices_from_schedules(schedules, FRIDAY, AMSTERDAM) == []


def test_dynamic_prices_keep_their_value_and_get_a_timezone():
    """The times of myenergi have no timezone: they are the wall clock of the home."""
    prices = prices_from_intervals(reply(intervals(FRIDAY)), FRIDAY, AMSTERDAM)

    assert [price.value for price in prices] == [float(row) for row in range(48)]
    assert prices[3].start.isoformat() == "2026-12-25T01:30:00+01:00"
    assert prices[3].end.isoformat() == "2026-12-25T02:00:00+01:00"


def test_dynamic_prices_of_another_day_are_left_out():
    """Only the day asked for is returned."""
    rows = intervals(FRIDAY) + intervals(SUNDAY)

    prices = prices_from_intervals(reply(rows), SUNDAY, AMSTERDAM)

    assert len(prices) == 48
    assert prices[0].start.date() == SUNDAY


@pytest.mark.parametrize(
    "row",
    [
        None,
        {},
        {"validFrom": "nonsense", "valueWithVAT": 1.0},
        {"validFrom": None, "valueWithVAT": 1.0},
        {"validFrom": "2026-12-25T00:30:00"},
        {"validFrom": "2026-12-25T00:30:00", "valueWithVAT": None},
        {"validFrom": "2026-12-25T00:30:00", "valueWithVAT": "1.0"},
    ],
)
def test_malformed_dynamic_price_is_skipped(row):
    """One unusable row leaves a gap; the other half hours stay."""
    rows = intervals(FRIDAY, count=1) + [row]

    prices = prices_from_intervals(reply(rows), FRIDAY, AMSTERDAM)

    assert [price.value for price in prices] == [0.0]


@pytest.mark.parametrize(
    ("day", "half_hours"), [(CLOCKS_FORWARD, 46), (CLOCKS_BACK, 50)]
)
def test_days_when_the_clock_changes(day, half_hours):
    """These days have 23 or 25 hours; the prices follow each other without a gap."""
    from_schedule = prices_from_schedules(EVERY_DAY, day, AMSTERDAM)
    dynamic = prices_from_intervals(reply(intervals(day)), day, AMSTERDAM)

    for prices in (from_schedule, dynamic):
        assert len(prices) == half_hours
        starts = [price.start.timestamp() for price in prices]
        ends = [price.end.timestamp() for price in prices]
        assert starts[1:] == ends[:-1]
        assert {end - start for start, end in zip(starts, ends, strict=True)} == {1800}


@pytest.mark.parametrize("answer", [None, {}, {"energyPrices": None}])
def test_reply_without_prices_is_empty(answer):
    """A day that is not published yet has no prices."""
    assert prices_from_intervals(answer, FRIDAY, AMSTERDAM) == []


def test_first_of_two_rows_for_the_same_time_counts():
    """A repeated time keeps the price that was sent first."""
    first, again = intervals(FRIDAY, count=1) * 2
    rows = [first, {**again, "valueWithVAT": 9.0}]

    assert prices_from_intervals(reply(rows), FRIDAY, AMSTERDAM)[0].value == 0.0


def test_one_price_matches_any_moment_when_the_clock_goes_back():
    """The hour that comes twice has its own prices, also when compared directly."""
    prices = prices_from_schedules(EVERY_DAY, CLOCKS_BACK, AMSTERDAM)
    second_quarter_past_two = datetime(2026, 10, 25, 2, 15, fold=1, tzinfo=AMSTERDAM)

    now = [p for p in prices if p.start <= second_quarter_past_two < p.end]

    assert [p.start.isoformat() for p in now] == ["2026-10-25T02:00:00+01:00"]
    assert all(p.start < p.end for p in prices)


def test_day_as_text():
    """The day is accepted as text too, as Hub.price_intervals() does."""
    day = FRIDAY.isoformat()

    assert prices_from_schedules(
        EVERY_DAY, day, AMSTERDAM
    ) == prices_from_schedules(EVERY_DAY, FRIDAY, AMSTERDAM)
    assert prices_from_intervals(
        reply(intervals(FRIDAY)), day, AMSTERDAM
    ) == prices_from_intervals(reply(intervals(FRIDAY)), FRIDAY, AMSTERDAM)


@pytest.mark.parametrize("schedules", [{"message": "error"}, "error", 5, False])
def test_wrong_schedules_reply_is_an_error(schedules):
    """A reply that is not a list of schedules is reported, not read as no prices."""
    with pytest.raises(MyenergiException):
        prices_from_schedules(schedules, FRIDAY, AMSTERDAM)


@pytest.mark.parametrize(
    "answer",
    [[], [{}], "error", 5, {"message": "error"}, {"energyPrices": "error"}],
)
def test_wrong_intervals_reply_is_an_error(answer):
    """A reply without a list of prices is reported, not read as no prices."""
    with pytest.raises(MyenergiException):
        prices_from_intervals(answer, FRIDAY, AMSTERDAM)


def test_no_schedules_means_no_prices():
    """No stored schedule gives no prices."""
    assert prices_from_schedules(None, FRIDAY, AMSTERDAM) == []
    assert prices_from_schedules([], FRIDAY, AMSTERDAM) == []
