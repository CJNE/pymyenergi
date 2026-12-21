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


class FakeConnection:
    def __init__(self, app_email=None, app_password=None):
        self.app_email = app_email
        self.app_password = app_password
        self.calls = []
        self.post_reply = {"success": True, "commandId": "abc"}

    async def trpc_get(self, procedure, payload):
        self.calls.append((procedure, payload))
        return {"config": {"exportMargin": 6050, "minGreenLevel": 100}}

    async def trpc_post(self, procedure, payload):
        self.calls.append((procedure, payload))
        return self.post_reply


async def test_export_margin_get_and_set():
    conn = FakeConnection("a@b.c", "pw")
    zappi = Zappi(conn, 16042300)
    await zappi.refresh_extra()
    assert zappi.export_margin == 6050
    assert await zappi.set_export_margin(100)
    assert zappi.export_margin == 100
    assert conn.calls[-1] == (
        "device.userDeviceSettings.setSettings",
        {"deviceSerialNo": "16042300", "config": {"exportMargin": 100}},
    )


@pytest.mark.parametrize("reply", [{"success": False, "commandId": "abc"}, {}, None])
async def test_export_margin_not_confirmed_by_the_app_is_not_set(reply):
    """If the app does not answer success: true the change is reported as failed and not remembered."""
    conn = FakeConnection("a@b.c", "pw")
    zappi = Zappi(conn, 16042300)
    await zappi.refresh_extra()
    conn.post_reply = reply

    assert not await zappi.set_export_margin(100)
    assert zappi.export_margin == 6050


@pytest.mark.parametrize("value", [-50, 10050, 75])
async def test_export_margin_validation(value):
    zappi = Zappi(FakeConnection("a@b.c", "pw"), 16042300)
    with pytest.raises(ValueError):
        await zappi.set_export_margin(value)


async def test_export_margin_without_app_credentials():
    conn = FakeConnection()
    zappi = Zappi(conn, 16042300)
    await zappi.refresh_extra()
    assert zappi.export_margin is None
    assert not await zappi.set_export_margin(100)
    assert conn.calls == []


async def test_refresh_extra_keeps_working_when_the_app_read_fails():
    """A failed app settings read is logged and leaves the export margin unknown; it does not raise."""

    class BrokenConnection(FakeConnection):
        async def trpc_get(self, procedure, payload):
            raise MyenergiException("CONNECTION_ERROR")

    zappi = Zappi(BrokenConnection("a@b.c", "pw"), 16042300)

    await zappi.refresh_extra()

    assert zappi.export_margin is None


@pytest.mark.parametrize("data", [[], 5, "x", {"config": []}, {"config": 5}])
async def test_refresh_extra_ignores_app_settings_of_the_wrong_type(data):
    """Settings that are not a dict with a dict `config` leave the export margin unknown; no exception."""

    class OddConnection(FakeConnection):
        async def trpc_get(self, procedure, payload):
            return data

    zappi = Zappi(OddConnection("a@b.c", "pw"), 16042300)

    await zappi.refresh_extra()

    assert zappi.export_margin is None
