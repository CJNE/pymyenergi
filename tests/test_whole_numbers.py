"""The cloud gets whole numbers, also when a caller passes a float.

Home Assistant passes action fields as floats, such as 60.0 minutes.
"""

from unittest.mock import AsyncMock

import pytest

from pymyenergi.eddi import Eddi
from pymyenergi.libbi import Libbi

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize(
    ("time", "url"),
    [
        (60.0, "/cgi-eddi-boost-E16042300-10-1-60"),
        ("60", "/cgi-eddi-boost-E16042300-10-1-60"),
        (0.0, "/cgi-eddi-boost-E16042300-1-1-0"),
        (1.0, "/cgi-eddi-boost-E16042300-10-1-1"),
        (0.5, "/cgi-eddi-boost-E16042300-1-1-0"),
    ],
)
async def test_eddi_boost_minutes(time, url):
    """Boost and cancel send whole minutes."""
    connection = AsyncMock()
    connection.get.return_value = {"status": 0}

    await Eddi(connection, 16042300).manual_boost("heater1", time)

    connection.get.assert_awaited_once_with(url)


async def test_libbi_charge_target():
    """The charge target is sent and remembered in whole Wh."""
    connection = AsyncMock()
    connection.app_email = "a@b.c"
    connection.app_password = "pw"
    libbi = Libbi(connection, 24047164)

    assert await libbi.set_charge_target(5000.0)

    connection.put.assert_awaited_once_with(
        "/api/AccountAccess/24047164/TargetEnergy?targetEnergy=5000", oauth=True
    )
    assert libbi.charge_target == 5.0
