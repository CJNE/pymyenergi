"""A device that is added while the client runs gets the name from the app."""

import pytest

from pymyenergi.client import MyenergiClient
from pymyenergi.exceptions import MyenergiException

from . import FakeAppLogin

pytestmark = pytest.mark.asyncio


class FakeHub(FakeAppLogin):
    """A hub with one Zappi; a test can add more."""

    username = "10000000"

    def __init__(self):
        self.names = {"Z1": "Garage"}
        self.serials = [1]
        self.urls = []

    async def get(self, url, data=None, oauth=False):
        self.urls.append(url)
        if url == "/cgi-get-app-key-":
            names = [{"key": key, "val": name} for key, name in self.names.items()]
            return {"H10000000": names}
        return [{"zappi": [{"sno": serial} for serial in self.serials]}]

    def times_names_read(self):
        return self.urls.count("/cgi-get-app-key-")


async def test_new_device_gets_its_name():
    """The names are read again when the hub reports a new serial number."""
    hub = FakeHub()
    client = MyenergiClient(hub)
    await client.refresh()
    hub.names["Z2"] = "Driveway"
    hub.serials.append(2)

    await client.refresh()

    assert [device.name for device in client.get_devices_sync()] == [
        "Garage",
        "Driveway",
    ]


async def test_names_are_not_read_on_every_refresh():
    """Known devices, also one without a name, do not cause an extra request."""
    hub = FakeHub()
    hub.serials.append(2)
    client = MyenergiClient(hub)

    for _ in range(3):
        await client.refresh()

    assert hub.times_names_read() == 1
    assert client.devices[2].name == "zappi-2"


async def test_failed_names_read_does_not_stop_the_refresh(monkeypatch):
    """A name is cosmetic: the devices are still read when the names are not."""
    hub = FakeHub()
    client = MyenergiClient(hub)
    await client.refresh()
    hub.serials.append(2)
    get = hub.get

    async def get_without_names(url, data=None, oauth=False):
        if url == "/cgi-get-app-key-":
            raise MyenergiException("boom")
        return await get(url, data, oauth)

    monkeypatch.setattr(hub, "get", get_without_names)

    await client.refresh()

    assert [device.name for device in client.get_devices_sync()] == [
        "Garage",
        "zappi-2",
    ]
