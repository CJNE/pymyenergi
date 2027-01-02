"""A device used on its own, created with only its serial number."""

from unittest.mock import AsyncMock

import pytest

from pymyenergi.eddi import Eddi
from pymyenergi.exceptions import MyenergiException
from pymyenergi.libbi import Libbi
from pymyenergi.zappi import Zappi

pytestmark = pytest.mark.asyncio


def connection():
    """A connection that accepts every command"""
    return AsyncMock(has_app_login=True, get=AsyncMock(return_value={"status": 0}))


@pytest.mark.parametrize("device_class", [Zappi, Eddi, Libbi])
async def test_energy_can_be_read_before_the_first_refresh(device_class):
    """The serial number of the caller is enough to find the reply."""
    conn = connection()
    # imp is in Ws: 3 600 000 is 1 kWh
    conn.get.return_value = {"U12345678": [{"imp": 3600000}]}

    energy = await device_class(conn, 12345678).energy_today()

    assert energy["grid_import"] == 1


async def test_libbi_settings_can_be_read_before_the_first_refresh():
    """The app is asked about the serial number of the caller, not about None."""
    conn = connection()
    conn.get.side_effect = [
        {"content": {"12345678": True}},
        {"content": {"energyTarget": 5000}},
    ]
    libbi = Libbi(conn, 12345678)

    await libbi.refresh_extra()

    assert libbi.charge_from_grid is True
    assert libbi.charge_target == 5


async def test_zappi_refresh_works_without_the_boost_timers():
    """The timers are extra: a failed read keeps the new device values."""
    conn = connection()
    conn.get.side_effect = [{"zappi": [{"sno": 1, "zmo": 2}]}, MyenergiException(500)]
    zappi = Zappi(conn, 1)
    zappi.boost_data = {"boostTimes": []}

    await zappi.refresh()

    assert zappi.charge_mode == "Eco"
    assert zappi.boost_data == {"boostTimes": []}


async def test_a_stopped_zappi_cannot_boost():
    """Stopping changes the charge mode at once, as choosing Stopped does."""
    zappi = Zappi(connection(), 1, {"sno": 1, "zmo": 3})

    await zappi.stop_charge()

    assert zappi.charge_mode == "Stopped"
    assert await zappi.start_boost(5) is False


@pytest.mark.parametrize(
    ("device", "method", "args"),
    [
        (Zappi, "set_charge_mode", ("Turbo",)),
        (Zappi, "set_phase_setting", ("2",)),
        (Eddi, "set_operating_mode", ("Turbo",)),
        (Eddi, "manual_boost", ("Kettle", 10)),
        (Eddi, "set_heater_priority", ("Kettle",)),
        (Libbi, "set_operating_mode", ("Turbo",)),
    ],
)
async def test_an_unknown_choice_names_the_possible_ones(device, method, args):
    """Every device refuses it the same way, before anything is sent."""
    conn = connection()

    with pytest.raises(ValueError, match=f"must be one of .*, got '{args[0]}'"):
        await getattr(device(conn, 1), method)(*args)

    conn.get.assert_not_awaited()
