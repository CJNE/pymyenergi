"""The number setters take what callers really pass: int, float or text.

ha-myenergi passes floats for boosts and the command line passes text.
"""

from unittest.mock import AsyncMock

import pytest

from pymyenergi.eddi import Eddi
from pymyenergi.libbi import Libbi
from pymyenergi.zappi import Zappi


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [30, 30.0, "30"])
@pytest.mark.parametrize(
    ("device", "call", "url"),
    [
        (Zappi, lambda d, v: d.set_priority(v), "/cgi-set-priority-Z1-30"),
        (Zappi, lambda d, v: d.set_minimum_green_level(v), "/cgi-set-min-green-Z1-30"),
        (Zappi, lambda d, v: d.start_boost(v), "/cgi-zappi-mode-Z1-0-10-30-0000"),
        (
            Zappi,
            lambda d, v: d.start_smart_boost(v, "07:00"),
            "/cgi-zappi-mode-Z1-0-11-30-0700",
        ),
        (Eddi, lambda d, v: d.manual_boost("heater1", v), "/cgi-eddi-boost-E1-10-1-30"),
    ],
)
async def test_hub_setter_takes_any_number(device, call, url, value):
    """An int, a float and text send the same whole number to the hub."""
    connection = AsyncMock()
    connection.get.return_value = {"status": 0}

    await call(device(connection, 1, {"zmo": 2}), value)

    connection.get.assert_awaited_once_with(url)


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [1500, 1500.0, "1500"])
async def test_app_setter_takes_any_number(value):
    """The Libbi settings that go to the app take the same three."""
    connection = AsyncMock()
    connection.has_app_login = True
    connection.put.return_value = {"status": True}
    connection.trpc_post.return_value = {"success": True}
    libbi = Libbi(connection, 1, {})

    assert await libbi.set_charge_target(value) is True
    assert await libbi.set_export_margin(value) is True

    connection.put.assert_awaited_once_with(
        "/api/AccountAccess/1/TargetEnergy?targetEnergy=1500", oauth=True
    )
    assert connection.trpc_post.await_args.args[1]["config"] == {"exportMargin": 1500}
