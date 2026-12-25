"""Nothing malformed is sent to myenergi: times as HHMM, no negative numbers."""

from unittest.mock import AsyncMock

import pytest

from pymyenergi.eddi import Eddi
from pymyenergi.exceptions import MyenergiException
from pymyenergi.libbi import Libbi
from pymyenergi.zappi import Zappi


def hub(*replies):
    """A connection whose commands answer with `replies`, or with success."""
    connection = AsyncMock()
    if replies:
        connection.get.side_effect = list(replies)
    else:
        connection.get.return_value = {"status": 0}
    return connection


@pytest.mark.asyncio
@pytest.mark.parametrize("complete_by", ["07:00", "7:00", "0700", "700", "07:00:00"])
async def test_a_smart_boost_time_is_sent_as_hhmm(complete_by):
    """ "7:00" was sent as 700, and seconds were sent along."""
    connection = hub()

    await Zappi(connection, 1, {}).start_smart_boost(5, complete_by)

    connection.get.assert_awaited_once_with("/cgi-zappi-mode-Z1-0-11-5-0700")


@pytest.mark.asyncio
@pytest.mark.parametrize("complete_by", ["", "soon", "7", "24:00", "07:60", "07.00"])
async def test_text_that_is_not_a_time_is_not_sent(complete_by):
    """It is refused with a message."""
    connection = hub()

    with pytest.raises(ValueError, match="HH:MM"):
        await Zappi(connection, 1, {}).start_smart_boost(5, complete_by)

    connection.get.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("device", "call"),
    [
        (Zappi, lambda d: d.set_priority(-1)),
        (Zappi, lambda d: d.start_boost(-5)),
        (Zappi, lambda d: d.start_smart_boost(-5, "07:00")),
        (Libbi, lambda d: d.set_charge_target(-5)),
    ],
)
async def test_a_negative_number_is_not_sent(device, call):
    """A minus sign would break the address the command is sent to."""
    connection = hub()

    with pytest.raises(ValueError, match="negative"):
        await call(device(connection, 1, {"zmo": 2}))

    connection.get.assert_not_awaited()
    connection.put.assert_not_awaited()


@pytest.mark.asyncio
async def test_negative_boost_minutes_cancel_the_boost():
    """Less than 1 minute cancels, and 0 is sent with it."""
    connection = hub()

    await Eddi(connection, 1, {}).manual_boost("heater1", -5)

    connection.get.assert_awaited_once_with("/cgi-eddi-boost-E1-1-1-0")


@pytest.mark.asyncio
async def test_the_check_period_is_sent_back_as_a_number():
    """The hub may give it as text."""
    connection = hub({"status": 0, "cpm": "15"}, {"status": 0})

    await Eddi(connection, 1, {}).set_heater_priority("heater2")

    connection.get.assert_awaited_with("/cgi-set-heater-priority-E1-2-15")


@pytest.mark.asyncio
async def test_an_unusable_check_period_is_not_sent_back():
    """Nothing is changed, and the caller hears why."""
    connection = hub({"status": 0, "cpm": "x-1"})

    with pytest.raises(MyenergiException):
        await Eddi(connection, 1, {}).set_heater_priority("heater2")

    assert connection.get.await_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [-0.5, "-0"])
@pytest.mark.parametrize(
    ("device", "call"),
    [
        (Zappi, lambda d, v: d.set_priority(v)),
        (Zappi, lambda d, v: d.start_boost(v)),
        (Zappi, lambda d, v: d.start_smart_boost(v, "07:00")),
        (Zappi, lambda d, v: d.set_minimum_green_level(v)),
        (Libbi, lambda d, v: d.set_charge_target(v)),
        (Libbi, lambda d, v: d.set_export_margin(v)),
    ],
)
async def test_a_negative_fraction_is_not_read_as_zero(device, call, value):
    """int() turns -0.5 into 0, so the sign is checked first. "-0" is just 0."""
    connection = hub()
    connection.has_app_login = True
    connection.put.return_value = {"status": True}
    connection.trpc_post.return_value = {"success": True}
    command = call(device(connection, 1, {"zmo": 2}), value)

    if value == "-0":
        await command
        return
    with pytest.raises(ValueError):
        await command

    connection.get.assert_not_awaited()
    connection.put.assert_not_awaited()
    connection.trpc_post.assert_not_awaited()
