"""The names of the devices, which the hub sends apart from their values."""

import pytest

from pymyenergi.client import MyenergiClient
from pymyenergi.exceptions import MyenergiException

from . import FakeAppLogin

pytestmark = pytest.mark.asyncio


class NamesConnection(FakeAppLogin):
    """A hub with one Zappi; tests add devices and names."""

    username = "90000009"
    app_email = None
    app_password = None

    def __init__(self):
        self.names = [{"key": "Z1", "val": "Garage"}]
        self.status = [{"zappi": [{"sno": 1}]}]
        self.name_reads = 0
        self.names_fail = False

    async def get(self, url, data=None, oauth=False):
        if not url.startswith("/cgi-get-app-key-"):
            return self.status
        self.name_reads += 1
        if self.names_fail:
            raise MyenergiException(500)
        return {"H90000009": self.names}


async def test_a_device_added_later_gets_its_own_name():
    """The names are read again when a new device appears, not at every refresh."""
    conn = NamesConnection()
    client = MyenergiClient(conn)
    await client.refresh()
    await client.refresh()
    assert conn.name_reads == 1

    conn.names = [*conn.names, {"key": "E2", "val": "Boiler"}]
    conn.status = [*conn.status, {"eddi": [{"sno": 2}]}]
    await client.refresh()
    await client.refresh()

    assert client.devices[2].name == "Boiler"
    assert conn.name_reads == 2


async def test_a_new_device_works_when_the_names_cannot_be_read():
    """Names are extra: without them the new device gets a made-up one."""
    conn = NamesConnection()
    client = MyenergiClient(conn)
    await client.refresh()

    conn.names_fail = True
    conn.status = [*conn.status, {"eddi": [{"sno": 2}]}]
    await client.refresh()

    assert client.devices[2].name == "eddi-2"
    assert client.devices[1].name == "Garage"
