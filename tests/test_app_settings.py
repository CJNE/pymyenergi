"""Reading a device's settings as the app sees them (pymyenergi/base_device.py)."""

from unittest.mock import AsyncMock

import pytest

from pymyenergi.eddi import Eddi
from pymyenergi.harvi import Harvi
from pymyenergi.libbi import Libbi
from pymyenergi.zappi import Zappi

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize("device_class", [Zappi, Eddi, Harvi, Libbi])
async def test_app_settings_returns_the_reply(device_class):
    """app_settings() asks for this device's settings and returns them as sent."""
    connection = AsyncMock()
    connection.trpc_get.return_value = {"config": {"ct1Type": 5}}
    device = device_class(connection, 16042300)

    assert await device.app_settings() == {"config": {"ct1Type": 5}}
    connection.trpc_get.assert_awaited_once_with(
        "device.userDeviceSettings.getSettings", {"deviceSerialNo": "16042300"}
    )
