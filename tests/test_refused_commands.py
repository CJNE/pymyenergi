"""A hub command that is refused (HTTP 200 with a status other than 0) is an error."""

from unittest.mock import AsyncMock

import pytest

from pymyenergi.eddi import Eddi
from pymyenergi.exceptions import MyenergiException
from pymyenergi.libbi import Libbi
from pymyenergi.zappi import Zappi

pytestmark = pytest.mark.asyncio

COMMANDS = [
    (Zappi, "set_minimum_green_level", (50,)),
    (Zappi, "set_phase_setting", ("1",)),
    (Zappi, "set_priority", (2,)),
    (Zappi, "unlock", ()),
    (Zappi, "cancel_smartregs_charge_delay", ()),
    (Eddi, "set_operating_mode", ("Stopped",)),
    (Eddi, "manual_boost", ("heater1", 20)),
    (Eddi, "manual_boost", ("heater1", 0)),
    (Eddi, "set_priority", (2,)),
    (Eddi, "set_heater_priority", ("heater2",)),
    (Libbi, "set_operating_mode", ("Normal",)),
    (Libbi, "set_priority", (2,)),
]


def make_device(device_class, reply):
    connection = AsyncMock()
    connection.get.return_value = reply
    return device_class(connection, "12345678", {})


@pytest.mark.parametrize(("device_class", "method", "args"), COMMANDS)
async def test_refused_command_raises_and_keeps_data(device_class, method, args):
    """A refusal raises and the new value is not shown as if it was accepted."""
    device = make_device(device_class, {"status": "-12", "statustext": ""})
    before = dict(device.data)

    with pytest.raises(MyenergiException, match="COMMAND_REFUSED_-12"):
        await getattr(device, method)(*args)

    assert device.data == before


@pytest.mark.parametrize(("device_class", "method", "args"), COMMANDS)
@pytest.mark.parametrize(
    "reply", [{"status": 0, "statustext": ""}, {"status": "0"}, {"mgl": 50}]
)
async def test_accepted_command_succeeds(device_class, method, args, reply):
    """A status of 0, as a number or text, or no status at all is success."""
    device = make_device(device_class, reply)

    assert await getattr(device, method)(*args) is True
