"""The energy totals of a day: the cloud sends joules per hour, callers get kWh"""

from datetime import UTC
from datetime import datetime
from datetime import timedelta
from unittest.mock import AsyncMock

import pytest

from pymyenergi.libbi import Libbi
from pymyenergi.zappi import Zappi

pytestmark = pytest.mark.asyncio

KWH = 3_600_000
DAY = datetime(2026, 12, 24, tzinfo=UTC)


def device(device_class, rows, data=None):
    """A device whose history reply holds these rows."""
    connection = AsyncMock()
    connection.get.return_value = {"U1": rows}
    return device_class(connection, 1, {"sno": 1, **(data or {})})


async def test_each_field_becomes_its_own_total_in_kwh():
    """Every field ends up in the right total, added up over the hours."""
    rows = [
        {"gep": 100 * KWH, "imp": 200 * KWH, "exp": 300 * KWH, "h1b": 10 * KWH},
        {"bcp1": 400 * KWH, "bdp1": 500 * KWH, "h2b": 20 * KWH, "h3b": 30 * KWH},
        {"ive1": 600 * KWH, "ivi1": 700 * KWH, "h1d": 40 * KWH, "h2d": 50 * KWH},
        {"gep": 1 * KWH, "h3d": 60 * KWH},
    ]

    assert await device(Libbi, rows).history_energy_hours(DAY) == {
        "generated": 101,
        "grid_import": 200,
        "grid_export": 300,
        "battery_charge": 400,
        "battery_discharge": 500,
        "inverter_export": 600,
        "inverter_import": 700,
        "device_boosted": 60,
        "device_green": 150,
        "device_total": 210,
    }


async def test_clamp_energy_is_net_and_added_up_per_role():
    """A clamp counts both directions; clamps with the same role are one total."""
    rows = [
        {"pect1": 500 * KWH, "nect1": 100 * KWH, "pect4": 30 * KWH, "nect6": 7 * KWH}
    ]
    roles = {"ectt1": "Internal Load", "ectt4": "Grid", "ectt6": "Grid"}

    totals = await device(Zappi, rows, roles).history_energy_hours(DAY)

    assert totals["ct_internal_load"] == 400
    assert totals["ct_grid"] == 23


async def test_grid_clamp_energy_falls_back_to_import_minus_export():
    """The hourly history sends no clamp energy; grid net is import minus export."""
    rows = [{"imp": 5 * KWH, "exp": 2 * KWH}, {"exp": 4 * KWH}]
    roles = {"ectt1": "Internal Load", "ectt4": "Grid", "ectt5": "Grid"}
    zappi = device(Zappi, rows, roles)

    totals = await zappi.history_energy_hours(DAY)

    assert totals["ct_grid"] == -1


@pytest.mark.parametrize(
    "role", ["Internal Load", "Generation", "Storage", "AC Battery"]
)
async def test_clamp_energy_that_was_not_sent_is_unknown(role):
    """A clamp other than grid has no energy without clamp fields, not 0."""
    zappi = device(Zappi, [{"imp": 5 * KWH}], {"ectt1": role})

    totals = await zappi.history_energy_hours(DAY)

    assert totals["ct_" + role.replace(" ", "_").lower()] is None


async def test_show_leaves_out_unknown_clamp_energy():
    """show() prints no line for a clamp total that is unknown."""
    zappi = device(Zappi, [{"imp": KWH}], {"ectt1": "Internal Load"})
    await zappi.refresh_history_data(DAY, 24, "hour")

    assert "Energy ct_internal_load" not in zappi.show()


async def test_hours_and_minutes_ask_for_the_given_period():
    """The address holds the day, the start hour and the length of the period."""
    zappi = device(Zappi, [{"pvp1": 100 * KWH}])
    start = DAY.replace(hour=5)

    assert "pv_total" not in await zappi.history_energy_hours(start)
    zappi._connection.get.assert_awaited_with("/cgi-jdayhour-Z1-2026-12-24-5-24")

    assert (await zappi.history_energy_minutes(start))["pv_total"] == 100
    zappi._connection.get.assert_awaited_with("/cgi-jday-Z1-2026-12-24-5-0-1440")


async def test_energy_is_rounded_to_hundredths():
    """A joule more or less does not show up as a long row of decimals."""
    third = KWH // 3
    fields = ["gep", "imp", "exp", "bcp1", "bdp1", "ive1", "ivi1", "pvp1", "h1b"]
    rows = [dict.fromkeys(fields, third) | {"h1d": 2 * third, "pect1": third}]
    libbi = device(Libbi, rows, {"ectt1": "Grid"})

    totals = await libbi.history_energy_minutes(DAY)

    assert totals.pop("device_green") == 0.67
    assert totals.pop("device_total") == 1.0
    assert set(totals.values()) == {0.33}


async def test_without_a_start_the_period_ends_now():
    """Leaving out the start gives the last minutes or hours."""
    zappi = device(Zappi, [])
    start = datetime.now(UTC) - timedelta(hours=48)

    await zappi.history_energy_hours(None, 48)
    await zappi.history_energy_minutes(None, 48 * 60)

    urls = [call.args[0] for call in zappi._connection.get.await_args_list]
    day = f"{start.year}-{start.month}-{start.day}"
    assert urls == [
        f"/cgi-jdayhour-Z1-{day}-{start.hour}-48",
        f"/cgi-jday-Z1-{day}-{start.hour}-0-2880",
    ]
