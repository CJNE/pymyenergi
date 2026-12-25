import pytest

from pymyenergi.client import MyenergiClient

from . import FakeAppLogin

pytestmark = pytest.mark.asyncio

ZAPPI = {"sno": 1}
HARVI = {"sno": 2}


class SiteConnection(FakeAppLogin):
    username = "1234"
    app_email = None
    app_password = None

    def __init__(self):
        self.status = [{"zappi": [ZAPPI]}, {"harvi": [HARVI]}]

    async def get(self, url, data=None, oauth=False):
        if url.startswith("/cgi-get-app-key-"):
            return {"H1234": []}
        return self.status


async def test_a_device_missing_from_a_reply_is_kept():
    """Callers hold on to device objects, so a device must survive a gap."""
    conn = SiteConnection()
    client = MyenergiClient(conn)
    await client.refresh()
    harvi = client.devices[2]

    conn.status = [{"zappi": [ZAPPI]}]
    await client.refresh()
    assert client.devices[2] is harvi

    conn.status = [{"zappi": [ZAPPI]}, {"harvi": [{"sno": 2, "ectp1": 5}]}]
    await client.refresh()
    assert client.devices[2] is harvi
    assert harvi.ct1.power == 5


async def test_device_without_a_serial_number_is_left_out(caplog):
    """It cannot be told apart from others, so only the devices around it are used."""
    conn = SiteConnection()
    conn.status = [{"zappi": [{"sta": 1}, ZAPPI]}]
    client = MyenergiClient(conn)

    for _ in range(2):
        await client.refresh()

    assert list(client.devices) == [1]
    assert caplog.text.count("without a serial number") == 1
