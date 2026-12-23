from unittest.mock import AsyncMock

import pytest

from pymyenergi.exceptions import WrongAppCredentials
from pymyenergi.libbi import Libbi

pytestmark = pytest.mark.asyncio


class MockLibbiConnection:
    def __init__(self, app_email="user@example.com", app_password="password"):
        self.app_email = app_email
        self.app_password = app_password
        self.post = AsyncMock(return_value={})


async def test_refresh(libbi_fetch_data_fixture):
    """Test Libbi data"""
    libbi = Libbi({}, 24047164)
    await libbi.refresh()
    assert libbi.serial_number == 24047164


class ReadConnection:
    """Answers the app reads that Libbi.refresh_extra makes."""

    def __init__(self, hub_id):
        self.app_email = "user@example.com"
        self.app_password = "password"
        self.hub_id = hub_id
        self.urls = []

    async def trpc_get(self, procedure, payload):
        return {"config": {}}

    async def get(self, url, data=None, oauth=False):
        self.urls.append(url)
        if "LibbiMode" in url:
            return {"content": {"24047164": True}}
        if "LibbiChargeSetup" in url:
            return {"content": {"energyTarget": 5000}}
        raise AssertionError(f"Unexpected read {url}")


async def test_refresh_extra_reads_only_the_libbi_settings():
    """The tariff belongs to the Hub: a Libbi reads charge from grid and charge target only."""
    conn = ReadConnection(hub_id="hub1")
    libbi = Libbi(conn, 24047164, {"sno": 24047164})

    await libbi.refresh_extra()

    assert len(conn.urls) == 2
    assert libbi.charge_from_grid is True
    assert libbi.charge_target == 5.0
    assert not hasattr(libbi, "get_tariff")


async def test_refused_app_login_does_not_stop_a_refresh(caplog):
    """Without a working app login the app settings are unknown, not an error."""

    class RefusedConnection:
        app_email = "me@example.com"
        app_password = "x"

        async def get(self, url, data=None, oauth=False):
            raise WrongAppCredentials()

    libbi = Libbi(RefusedConnection(), "24047164")

    await libbi.refresh_extra()

    assert libbi.charge_target is None
    assert libbi.charge_from_grid is None
    assert "Could not fetch the libbi app settings" in caplog.text


MODE = {"content": {"24047164": True}}
TARGET = {"content": {"energyTarget": 5000}}
BAD_APP_REPLIES = [
    pytest.param({"status": -1}, TARGET, id="no-content"),
    pytest.param({"content": None}, TARGET, id="content-null"),
    pytest.param({"content": {}}, TARGET, id="no-serial"),
    pytest.param({"content": {"24047164": "false"}}, TARGET, id="mode-text"),
    pytest.param(MODE, [], id="not-an-object"),
    pytest.param(MODE, {"content": {}}, id="no-target"),
    pytest.param(MODE, {"content": {"energyTarget": "5000"}}, id="target-text"),
    pytest.param(MODE, {"content": {"energyTarget": True}}, id="target-bool"),
]


@pytest.mark.parametrize(("mode", "target"), BAD_APP_REPLIES)
async def test_malformed_app_reply_keeps_the_last_values(mode, target, caplog):
    """A wrong-shaped app reply does not stop the refresh: it warns and keeps what was read before."""
    conn = ReadConnection(hub_id="hub1")
    libbi = Libbi(conn, 24047164, {"sno": 24047164})
    await libbi.refresh_extra()
    conn.get = AsyncMock(side_effect=[mode, target])

    await libbi.refresh_extra()

    assert libbi.charge_from_grid is True
    assert libbi.charge_target == 5.0
    assert "Could not fetch the libbi app settings" in caplog.text
