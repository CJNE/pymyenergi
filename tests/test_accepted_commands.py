"""What a setter does when myenergi accepts the command, and where its limits are."""

from unittest.mock import AsyncMock

import pytest

from pymyenergi.connection import Connection
from pymyenergi.eddi import Eddi
from pymyenergi.libbi import Libbi
from pymyenergi.zappi import Zappi


def accepting(device_class):
    """A device in Eco mode whose commands are all accepted."""
    connection = AsyncMock(has_app_login=True)
    connection.get.return_value = {"status": 0, "cpm": 0}
    connection.put.return_value = {"status": True}
    connection.trpc_post.return_value = {"success": True}
    return device_class(connection, 1, {"sno": 1, "zmo": 2})


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("device_class", "method", "args"),
    [
        (Zappi, "stop_charge", []),
        (Zappi, "stop_boost", []),
        (Zappi, "set_charge_mode", ["Eco"]),
        (Zappi, "set_minimum_green_level", [0]),
        (Zappi, "set_minimum_green_level", [100]),
        (Zappi, "set_battery_discharge", [True]),
        (Zappi, "set_phase_setting", ["auto"]),
        (Zappi, "start_boost", [5]),
        (Zappi, "start_smart_boost", [5, "07:00"]),
        (Zappi, "unlock", []),
        (Zappi, "cancel_smartregs_charge_delay", []),
        (Zappi, "set_priority", [0]),
        (Zappi, "set_export_margin", [0]),
        (Zappi, "set_export_margin", [10000]),
        (Eddi, "set_operating_mode", ["Normal"]),
        (Eddi, "manual_boost", ["heater1", 1]),
        (Eddi, "set_heater_priority", ["heater2"]),
        (Eddi, "set_priority", [1]),
        (Libbi, "set_operating_mode", ["Normal"]),
        (Libbi, "set_charge_from_grid", [False]),
        (Libbi, "set_charge_target", [0]),
        (Libbi, "set_export_margin", [50]),
        (Libbi, "set_priority", [1]),
    ],
)
async def test_an_accepted_command_returns_true(device_class, method, args):
    """ha-myenergi and the command line read anything else as a refusal."""
    assert await getattr(accepting(device_class), method)(*args) is True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "value"),
    [
        ("set_minimum_green_level", 101),
        ("set_minimum_green_level", -1),
        ("set_export_margin", 10050),
        ("set_export_margin", -50),
        ("set_export_margin", 25),
    ],
)
async def test_a_value_outside_the_limits_is_not_sent(method, value):
    """One step past each limit raises an error and sends nothing."""
    zappi = accepting(Zappi)

    with pytest.raises(ValueError, match="must be"):
        await getattr(zappi, method)(value)

    zappi._connection.get.assert_not_awaited()
    zappi._connection.trpc_post.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["get", "post", "put", "delete"])
async def test_a_request_goes_to_the_hub_unless_told_otherwise(method):
    """The app login is only used when asked for."""
    connection = Connection("10000000", "key")
    connection.send = AsyncMock()

    await getattr(connection, method)("/url")

    connection.send.assert_awaited_once_with(method.upper(), "/url", None, False)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("mode", "number", "sent"),
    [("Stopped", 0, "STOP"), ("Normal", 1, "BALANCE"), ("Export", 5, "DRAIN")],
)
async def test_the_libbi_modes_have_their_own_number(mode, number, sent):
    """The command holds a number, the reply of the hub a word."""
    libbi = accepting(Libbi)

    await libbi.set_operating_mode(mode)

    libbi._connection.get.assert_awaited_once_with(f"/cgi-libbi-mode-L1-{number}")
    assert libbi.get_mode_description(sent) == mode
