from unittest.mock import AsyncMock

import pytest

from pymyenergi.exceptions import MyenergiException
from pymyenergi.zappi import Zappi

pytestmark = pytest.mark.asyncio


async def test_refresh(zappi_fetch_data_fixture, zappi_fetch_boost_data_fixture):
    """Test Zappi data"""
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
