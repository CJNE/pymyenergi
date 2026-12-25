from datetime import UTC
from datetime import datetime
from datetime import timedelta

import pytest

from pymyenergi.client import MyenergiClient
from pymyenergi.exceptions import MyenergiException
from pymyenergi.exceptions import TimeoutException
from pymyenergi.exceptions import WrongCredentials

from . import FakeAppLogin

pytestmark = pytest.mark.asyncio


class SiteConnection(FakeAppLogin):
    """Three Zappis; the history of the first one fails."""

    username = "90000009"
    app_email = None
    app_password = None

    def __init__(self, error=None):
        self.error = error
        self.history_reads = []

    async def get(self, url, data=None, oauth=False):
        if url.startswith("/cgi-get-app-key-"):
            return {"H90000009": []}
        if url.startswith("/cgi-jdayhour-"):
            serial = url.split("-")[2][1:]
            self.history_reads.append(serial)
            if serial == "1":
                if self.error:
                    raise self.error
                return {"status": -14}
            return {f"U{serial}": [{"h1d": 3600000}]}
        return [{"zappi": [{"sno": 1}, {"sno": 2}, {"sno": 3}]}]


async def test_one_failing_device_does_not_stop_the_others():
    """The other devices get their history, and the failure is still raised."""
    client = MyenergiClient(SiteConnection())
    await client.refresh()

    with pytest.raises(MyenergiException, match="status -14"):
        await client.refresh_history_today()

    assert client.devices[2].energy_green == 1
    assert client.devices[3].energy_green == 1


@pytest.mark.parametrize("error", [TimeoutException(), WrongCredentials()])
async def test_a_timeout_or_refused_login_stops_at_once(error):
    """These would fail for every device, so the others are not asked."""
    conn = SiteConnection(error)
    client = MyenergiClient(conn)
    await client.refresh()

    with pytest.raises(type(error)):
        await client.refresh_history_today()

    assert conn.history_reads == ["1"]


async def test_a_gone_device_is_not_asked_for_history():
    """A removed device must not make every history refresh fail."""
    conn = SiteConnection()
    client = MyenergiClient(conn)
    await client.refresh()
    client.devices[1].missing_since = datetime.now(UTC) - timedelta(minutes=6)

    await client.refresh_history_today()

    assert conn.history_reads == ["2", "3"]
