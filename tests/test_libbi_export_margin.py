import pytest

from pymyenergi.exceptions import MyenergiException
from pymyenergi.libbi import Libbi

pytestmark = pytest.mark.asyncio

SERIAL = 24047164


class FakeConnection:
    """Answers the app reads of Libbi.refresh_extra and the export margin calls."""

    def __init__(self, app_email=None, app_password=None):
        self.app_email = app_email
        self.app_password = app_password
        self.hub_id = ""
        self.trpc_calls = []
        self.post_reply = {"success": True, "commandId": "abc"}

    async def get(self, url, data=None, oauth=False):
        if "LibbiMode" in url:
            return {"content": {str(SERIAL): True}}
        return {"content": {"energyTarget": 5000}}

    async def trpc_get(self, procedure, payload):
        self.trpc_calls.append((procedure, payload))
        # Reply recorded by the reporter of issue #80
        return {
            "serialNo": SERIAL,
            "deviceClass": "libbi",
            "config": {"exportMargin": 150},
        }

    async def trpc_post(self, procedure, payload):
        self.trpc_calls.append((procedure, payload))
        return self.post_reply


async def test_export_margin_get_and_set():
    """refresh_extra reads the export margin; a confirmed change is remembered."""
    conn = FakeConnection("a@b.c", "pw")
    libbi = Libbi(conn, SERIAL, {"sno": SERIAL})
    await libbi.refresh_extra()
    assert libbi.export_margin == 150
    assert await libbi.set_export_margin(300)
    assert libbi.export_margin == 300
    assert conn.trpc_calls[-1] == (
        "device.userDeviceSettings.setSettings",
        {"deviceSerialNo": str(SERIAL), "config": {"exportMargin": 300}},
    )


@pytest.mark.parametrize("reply", [{"success": False}, {}, None])
async def test_export_margin_not_confirmed_by_the_app_is_not_set(reply):
    """If the app does not answer success: true the change is reported as failed."""
    conn = FakeConnection("a@b.c", "pw")
    libbi = Libbi(conn, SERIAL, {"sno": SERIAL})
    await libbi.refresh_extra()
    conn.post_reply = reply
    assert not await libbi.set_export_margin(300)
    assert libbi.export_margin == 150


@pytest.mark.parametrize("value", [-50, 10050, 75])
async def test_export_margin_validation(value):
    """Only 0-10000 W in steps of 50 is accepted."""
    libbi = Libbi(FakeConnection("a@b.c", "pw"), SERIAL, {"sno": SERIAL})
    with pytest.raises(ValueError):
        await libbi.set_export_margin(value)


async def test_export_margin_without_app_credentials():
    """Without the app login nothing is read or sent."""
    conn = FakeConnection()
    libbi = Libbi(conn, SERIAL, {"sno": SERIAL})
    await libbi.refresh_extra()
    assert libbi.export_margin is None
    assert not await libbi.set_export_margin(100)
    assert conn.trpc_calls == []


async def test_export_margin_is_kept_when_reading_it_fails():
    """A failing app call does not fail the refresh, and the last margin stays."""
    conn = FakeConnection("a@b.c", "pw")
    libbi = Libbi(conn, SERIAL, {"sno": SERIAL})
    await libbi.refresh_extra()

    async def failing(procedure, payload):
        raise MyenergiException("CONNECTION_ERROR")

    conn.trpc_get = failing
    await libbi.refresh_extra()
    assert libbi.export_margin == 150
