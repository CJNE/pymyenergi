"""The site's energy when the device it comes from cannot be read."""

from datetime import UTC
from datetime import datetime

import pytest

from pymyenergi.client import MyenergiClient
from pymyenergi.exceptions import MyenergiException
from pymyenergi.exceptions import TimeoutException

from . import FakeAppLogin

pytestmark = pytest.mark.asyncio

MONDAY = datetime(2026, 1, 5, tzinfo=UTC)
TUESDAY = datetime(2026, 1, 6, tzinfo=UTC)


class SiteConnection(FakeAppLogin):
    """Two Zappis; `failing` holds the error of the history of each one that fails."""

    username = "90000009"
    app_email = None
    app_password = None

    def __init__(self):
        self.failing = {}
        self.imported = 1  # kWh

    async def get(self, url, data=None, oauth=False):
        if url.startswith("/cgi-get-app-key-"):
            return {"H90000009": []}
        if url.startswith("/cgi-jdayhour-"):
            serial = url.split("-")[2][1:]
            if serial in self.failing:
                raise self.failing[serial]
            return {f"U{serial}": [{"imp": self.imported * 3600000, "h1d": 3600000}]}
        return [{"zappi": [{"sno": 1}, {"sno": 2}]}]


async def read(client, day):
    await client.refresh_history(day, 24, "hour")


async def site_after_monday():
    """A client that has read Monday; its first Zappi gives the site's energy."""
    connection = SiteConnection()
    client = MyenergiClient(connection)
    await client.refresh()
    await read(client, MONDAY)
    assert client.energy_imported == 1
    return client, connection


@pytest.mark.parametrize(
    ("serial", "error"),
    [
        ("1", MyenergiException("CONNECTION_ERROR")),
        ("1", TimeoutException()),
        ("2", None),
    ],
)
async def test_the_site_energy_of_yesterday_is_not_kept_on_a_new_day(serial, error):
    """Unknown when the source was not read for the new day, kept when it was."""
    client, connection = await site_after_monday()
    connection.failing = {serial: error or MyenergiException("CONNECTION_ERROR")}

    with pytest.raises(MyenergiException):
        await read(client, TUESDAY)

    expected = 1 if serial == "2" else None
    assert client.energy_imported == expected
    assert client.energy_exported == (0 if expected else None)
    assert client.energy_generated == (0 if expected else None)
    assert client.energy_green == expected


async def test_the_site_energy_is_updated_when_a_later_device_times_out():
    """The source was read before the timeout, so its new day counts."""
    client, connection = await site_after_monday()
    connection.failing = {"2": TimeoutException()}
    connection.imported = 2

    with pytest.raises(TimeoutException):
        await read(client, TUESDAY)

    assert client.energy_imported == 2


async def test_a_failed_read_on_the_same_day_keeps_the_site_energy():
    """The values read earlier that day still count."""
    client, connection = await site_after_monday()
    connection.failing = {"1": MyenergiException("CONNECTION_ERROR")}

    with pytest.raises(MyenergiException):
        await read(client, MONDAY)

    assert client.energy_imported == 1
