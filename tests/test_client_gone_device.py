import pytest

from pymyenergi.client import MyenergiClient

from . import FakeAppLogin

pytestmark = pytest.mark.asyncio


def zappi(serial, grid, charging):
    return {
        "sno": serial,
        "grd": grid,
        "ectt1": "Internal Load",
        "ectp1": charging,
    }


class SiteConnection(FakeAppLogin):
    username = "90000009"
    app_email = None
    app_password = None

    def __init__(self, status):
        self.status = status

    async def get(self, url, data=None, oauth=False):
        if url.startswith("/cgi-get-app-key-"):
            return {"H90000009": []}
        if url.startswith("/cgi-jdayhour-"):
            serial = url.split("-")[2][1:]
            # imp is in Ws: 3 600 000 is 1 kWh
            return {f"U{serial}": [{"imp": 3600000 * int(serial)}]}
        return self.status


async def client_after_zappi_2_left():
    """A site whose second Zappi stopped being in the replies."""
    conn = SiteConnection(
        [{"zappi": [zappi(1, 100, 0)]}, {"zappi": [zappi(2, 5000, 7000)]}]
    )
    client = MyenergiClient(conn)
    await client.refresh()
    conn.status = [{"zappi": [zappi(1, -300, 0)]}]
    await client.refresh()
    return client


async def test_a_gone_device_leaves_the_power_totals():
    """Its old readings must not hide what the other devices measure now."""
    client = await client_after_zappi_2_left()

    assert client.power_grid == -300
    assert client.power_charging == 0


async def test_a_device_that_returns_counts_again():
    """Nothing has to be restarted when a device is back."""
    client = await client_after_zappi_2_left()
    client._connection.status = [
        {"zappi": [zappi(1, 100, 0)]},
        {"zappi": [zappi(2, 100, 7000)]},
    ]

    await client.refresh()

    assert client.power_charging == 7000


async def test_a_gone_device_is_not_the_source_of_the_energy_totals():
    """Energy totals come from a device that is still there."""
    client = await client_after_zappi_2_left()
    client.devices[2].is_vhub_enabled = True

    await client.refresh_history_today()

    assert client.energy_imported == 1
