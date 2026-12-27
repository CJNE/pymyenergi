from unittest.mock import AsyncMock

import pytest

from pymyenergi.exceptions import MyenergiException
from pymyenergi.exceptions import UnsupportedCommand
from pymyenergi.zappi import Zappi

pytestmark = pytest.mark.asyncio


async def test_refresh(zappi_fetch_data_fixture, zappi_fetch_boost_data_fixture):
    """A refresh reads the mode and session energy from the reply."""
    zappi = Zappi({}, 16042300)
    await zappi.refresh()
    assert zappi.serial_number == 16042300
    assert zappi.charge_mode == "Fast"
    assert zappi.charge_added == 4.2


MODE_COMMANDS = [
    ("set_charge_mode", ("Fast",)),
    ("stop_charge", ()),
    ("start_boost", (5,)),
    ("stop_boost", ()),
    ("start_smart_boost", (5, "07:00")),
]


@pytest.mark.parametrize("command,args", MODE_COMMANDS)
async def test_refused_mode_command_raises(command, args):
    """A refusal is HTTP 200 with a non-zero status; it must not look like success."""
    connection = AsyncMock()
    connection.get.return_value = {"status": "-12", "statustext": ""}
    zappi = Zappi(connection, 16042300, {"zmo": 3})

    with pytest.raises(MyenergiException, match="COMMAND_REFUSED_-12"):
        await getattr(zappi, command)(*args)

    assert zappi.charge_mode == "Eco+"


@pytest.mark.parametrize("reply", [{"status": 0, "statustext": ""}, {}])
async def test_accepted_mode_command(reply):
    """A status of 0, or none at all, is success."""
    connection = AsyncMock()
    connection.get.return_value = reply
    zappi = Zappi(connection, 16042300, {"zmo": 3})

    assert await zappi.set_charge_mode("Fast") is True

    assert zappi.charge_mode == "Fast"


@pytest.mark.parametrize(
    "firmware,is_zappi_3,modes",
    [
        ("5500S5.826", True, ["Fast", "Eco+"]),
        ("3560S5.418", False, ["Fast", "Eco", "Eco+", "Stopped"]),
        ("5100S5.000", False, ["Fast", "Eco", "Eco+", "Stopped"]),
        (None, False, ["Fast", "Eco", "Eco+", "Stopped"]),
    ],
)
async def test_zappi_3_is_known_by_its_firmware(firmware, is_zappi_3, modes):
    """Only product code 5500 is a Zappi 3, and it has two charge modes."""
    zappi = Zappi(AsyncMock(), 16042300, {"fwv": firmware})

    assert zappi.is_zappi_3 is is_zappi_3
    assert zappi.charge_modes == modes


@pytest.mark.parametrize(
    "command,args",
    [
        ("set_charge_mode", ("Fast",)),
        ("set_charge_mode", ("Eco",)),
        ("set_charge_mode", ("Stopped",)),
        ("stop_charge", ()),
        ("start_boost", (5,)),
        ("stop_boost", ()),
        ("start_smart_boost", (5, "07:00")),
        ("set_phase_setting", ("auto",)),
    ],
)
async def test_zappi_3_command_it_ignores_raises(command, args):
    """A Zappi 3 answers these with success and does nothing, so none is sent."""
    connection = AsyncMock()
    zappi = Zappi(connection, 16042300, {"fwv": "5500S5.826", "zmo": 3})

    with pytest.raises(UnsupportedCommand, match="does not support this command"):
        await getattr(zappi, command)(*args)

    connection.get.assert_not_awaited()
    assert zappi.charge_mode == "Eco+"


async def test_zappi_3_boost_says_unsupported_in_any_mode():
    """In Fast mode a Zappi 3 boost must not tell the user to switch to Eco."""
    zappi = Zappi(AsyncMock(), 16042300, {"fwv": "5500S5.826", "zmo": 1})

    with pytest.raises(UnsupportedCommand):
        await zappi.start_boost(5)


@pytest.mark.parametrize("zmo,mode", [(1, "Fast"), (3, "eco+")])
async def test_zappi_3_accepts_the_mode_it_is_already_in(zmo, mode):
    """Asking for the current mode needs no command, so automations keep running."""
    connection = AsyncMock()
    zappi = Zappi(connection, 16042300, {"fwv": "5500S5.826", "zmo": zmo})

    assert await zappi.set_charge_mode(mode) is True

    connection.get.assert_not_awaited()


async def test_zappi_2_mode_command_is_still_sent():
    """Zappi 2 firmware keeps sending the mode command."""
    connection = AsyncMock()
    connection.get.return_value = {"status": 0}
    zappi = Zappi(connection, 16042300, {"fwv": "3560S5.418", "zmo": 3})

    assert await zappi.set_charge_mode("Fast") is True

    connection.get.assert_awaited_once_with("/cgi-zappi-mode-Z16042300-1-0-0-0000")


@pytest.mark.parametrize("sent,expected", [(True, True), (False, False), (None, None)])
async def test_battery_discharge_enabled(sent, expected):
    """Whether a Libbi may supply the Zappi; unknown when the hub does not say."""
    data = {} if sent is None else {"batteryDischargeEnabled": sent}
    zappi = Zappi(AsyncMock(), 16042300, data)

    assert zappi.battery_discharge_enabled is expected


@pytest.mark.parametrize("enabled,state", [(True, "true"), (False, "false")])
async def test_set_battery_discharge(enabled, state):
    """It sends the command the myenergi app sends and shows the new value at once."""
    connection = AsyncMock()
    connection.get.return_value = {"status": 0}
    zappi = Zappi(connection, 16042300, {"batteryDischargeEnabled": not enabled})

    assert await zappi.set_battery_discharge(enabled) is True

    connection.get.assert_awaited_once_with(f"/cgi-batt-discharge-Z16042300-{state}")
    assert zappi.battery_discharge_enabled is enabled


async def test_refused_battery_discharge_raises():
    """A refusal keeps the old value and does not look like success."""
    connection = AsyncMock()
    connection.get.return_value = {"status": -12}
    zappi = Zappi(connection, 16042300, {"batteryDischargeEnabled": False})

    with pytest.raises(MyenergiException, match="COMMAND_REFUSED_-12"):
        await zappi.set_battery_discharge(True)

    assert zappi.battery_discharge_enabled is False
