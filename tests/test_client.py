from datetime import UTC
from datetime import datetime
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from pymyenergi.client import MyenergiClient
from pymyenergi.eddi import Eddi
from pymyenergi.exceptions import MyenergiException
from pymyenergi.harvi import Harvi
from pymyenergi.libbi import Libbi
from pymyenergi.zappi import Zappi

from . import FakeAppLogin

# All test coroutines will be treated as marked.
pytestmark = pytest.mark.asyncio


class MockConnection(FakeAppLogin):
    """Connection to myenergi API."""

    def __init__(self, app_password, app_email) -> None:
        """Initialize connection object."""
        self.app_password = app_password
        self.app_email = app_email

    async def discoverLocations(self):
        return

    def checkAndUpdateToken(self):
        return

    async def send(self, method, url, json=None, oauth=False):
        return MagicMock()

    async def trpc_get(self, procedure, payload):
        return {"config": {}}

    async def get(self, url, data=None, oauth=False):
        return await self.send("GET", url, data, oauth)

    async def post(self, url, data=None, oauth=False):
        return await self.send("POST", url, data, oauth)

    async def put(self, url, data=None, oauth=False):
        return await self.send("PUT", url, data, oauth)

    async def delete(self, url, data=None, oauth=False):
        return await self.send("DELETE", url, data, oauth)


conn = MockConnection("test@test.com", "1234")


async def test_get_all_devices(client_fetch_data_fixture):
    client = MyenergiClient(conn)
    devices = await client.get_devices()
    assert len(devices) == 6


async def test_get_eddi_devices(client_fetch_data_fixture):
    client = MyenergiClient(conn)
    devices = await client.get_devices("eddi")
    assert len(devices) == 1
    assert isinstance(devices[0], Eddi)


async def test_get_zappi_devices(client_fetch_data_fixture):
    client = MyenergiClient(conn)
    devices = await client.get_devices("zappi")
    assert len(devices) == 2
    assert isinstance(devices[1], Zappi)


async def test_get_harvi_devices(client_fetch_data_fixture):
    client = MyenergiClient(conn)
    devices = await client.get_devices("harvi")
    assert len(devices) == 2
    assert isinstance(devices[1], Harvi)


async def test_1p_harvi_eddi_solar_battery(client_1p_zappi_harvi_solar_battery_fixture):
    client = MyenergiClient(conn)
    devices = await client.get_devices("harvi")
    assert len(devices) == 1
    assert isinstance(devices[0], Harvi)
    devices = await client.get_devices("zappi")
    assert len(devices) == 1
    assert isinstance(devices[0], Zappi)
    assert client.power_grid == 10000
    assert client.power_generation == 5000
    assert client.power_battery == 3000
    assert client.power_charging == 2000
    assert client.consumption_home == 16000


async def test_get_libbi_devices(client_fetch_data_fixture):
    client = MyenergiClient(conn)
    devices = await client.get_devices("libbi")
    assert len(devices) == 1
    assert isinstance(devices[0], Libbi)


async def test_refresh_survives_a_failing_app_api(client_fetch_data_fixture):
    """If the app API fails while a Zappi's settings are read, refresh() still finishes."""

    class AppDown(MockConnection):
        async def trpc_get(self, procedure, payload):
            raise MyenergiException("CONNECTION_ERROR")

    client = MyenergiClient(AppDown("test@test.com", "1234"))

    await client.refresh()

    assert len(client.devices) == 6


async def test_totals_include_ct4_to_ct6():
    """The extra CT clamps of a Zappi count towards the site totals."""
    zappi = {
        "sno": 1,
        "ectt4": "AC Battery",
        "ectp4": 100,
        "ectt5": "AC Battery",
        "ectp5": 20,
        "ectt6": "AC Battery",
        "ectp6": 3,
    }
    data = {"devices": [{"zappi": [zappi]}], "keys": {"site": []}}
    client = MyenergiClient(conn)

    with patch("pymyenergi.client.MyenergiClient.fetch_data", return_value=data):
        await client.refresh()

    assert client.power_battery == 123


async def test_totals_include_eddi_ct4_to_ct6():
    """The extra CT clamps of an Eddi+ count towards the site totals."""
    eddi = {
        "sno": 1,
        "ectt4": "AC Battery",
        "ectp4": 100,
        "ectt5": "AC Battery",
        "ectp5": 20,
        "ectt6": "AC Battery",
        "ectp6": 3,
    }
    data = {"devices": [{"eddi": [eddi]}], "keys": {"site": []}}
    client = MyenergiClient(conn)

    with patch("pymyenergi.client.MyenergiClient.fetch_data", return_value=data):
        await client.refresh()

    assert client.power_battery == 123


async def test_totals_include_eddi_ct3():
    """A battery on an Eddi's third clamp counts towards battery and home power."""
    eddi = {"sno": 1, "ectt3": "AC Battery", "ectp3": 700, "grd": 100}
    data = {"devices": [{"eddi": [eddi]}], "keys": {"site": []}}
    client = MyenergiClient(conn)

    with patch("pymyenergi.client.MyenergiClient.fetch_data", return_value=data):
        await client.refresh()

    assert client.power_battery == 700
    assert client.consumption_home == 800


async def test_device_missing_from_a_reply_keeps_the_time_it_vanished():
    """A device that drops out of the replies is kept, with when that began."""
    both = {"devices": [{"eddi": [{"sno": 1}, {"sno": 2}]}], "keys": {"site": []}}
    one = {"devices": [{"eddi": [{"sno": 1}]}], "keys": {"site": []}}
    client = MyenergiClient(conn)

    with patch(
        "pymyenergi.client.MyenergiClient.fetch_data",
        side_effect=[both, one, one, both],
    ):
        await client.refresh()
        assert [d.missing_since for d in client.devices.values()] == [None, None]

        before = datetime.now(UTC)
        await client.refresh()
        first, since = [d.missing_since for d in client.devices.values()]
        assert first is None
        assert before <= since <= datetime.now(UTC)

        # The time it vanished does not move with later replies
        await client.refresh()
        assert [d.missing_since for d in client.devices.values()] == [None, since]

        await client.refresh()
        assert [d.missing_since for d in client.devices.values()] == [None, None]


@pytest.mark.asyncio
async def test_an_unknown_kind_of_device_is_skipped_and_logged(caplog):
    """A new myenergi product must not break the devices we do know."""
    caplog.set_level("DEBUG", logger="pymyenergi")
    client = MyenergiClient(MockConnection(None, None))
    reply = [{"newone": [{"sno": 1}]}, {"harvi": [{"sno": 2}]}, {"asn": "s18"}]

    with patch.object(
        client, "fetch_data", return_value={"devices": reply, "keys": {}}
    ):
        await client.refresh()

    assert list(client.devices) == [2]
    assert [m for m in caplog.messages if "Unknown" in m] == [
        "Unknown device type: newone"
    ]
