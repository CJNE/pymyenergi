"""Reading the app settings apart from the devices."""

import pytest

from pymyenergi.client import MyenergiClient
from pymyenergi.exceptions import MyenergiException

from . import FakeAppLogin

pytestmark = pytest.mark.asyncio

LIBBI = 24047164
ZAPPI = 16042300


class AppServer(FakeAppLogin):
    """Answers the app reads and notes which ones were asked."""

    username = "10000000"
    app_email = "user@example.com"
    app_password = "password"

    def __init__(self):
        self.asked = []
        self.location_error = None
        # A part of a request, and what happens before its answer arrives
        self.during = None, None

    async def _ask(self, request):
        self.asked.append(request)
        part, event = self.during
        if part and part in request:
            await event()

    async def find_location(self):
        self.asked.append("location")
        if self.location_error:
            raise self.location_error

    async def get(self, url, data=None, oauth=False):
        await self._ask(url)
        if "LibbiMode" in url:
            return {"content": {str(LIBBI): True}}
        return {"content": {"energyTarget": 5000}}

    async def trpc_get(self, procedure, payload):
        await self._ask(f"margin {payload['deviceSerialNo']}")
        return {"config": {"exportMargin": 150}}

    async def put(self, url, data=None, oauth=False):
        return {"status": True}

    async def trpc_post(self, procedure, payload):
        return {"success": True}


@pytest.fixture(name="server")
def server_fixture():
    return AppServer()


def poll_a_site(monkeypatch, server, **options):
    """Return a client whose hub reports a Zappi and a Libbi."""
    client = MyenergiClient(server, **options)

    async def fetch_data():
        site = [{"zappi": [{"sno": ZAPPI}]}, {"libbi": [{"sno": LIBBI}]}]
        return {"devices": site, "keys": {}}

    monkeypatch.setattr(client, "fetch_data", fetch_data)
    return client


async def test_refresh_can_leave_the_app_settings_out(monkeypatch, server):
    """A caller that reads them apart gets the devices without any app request."""
    client = poll_a_site(monkeypatch, server, read_app_settings=False)

    await client.refresh()

    assert set(client.devices) == {ZAPPI, LIBBI}
    assert server.asked == []


async def test_all_app_settings_are_read_in_one_call(monkeypatch, server):
    """The export margin and the Libbi settings, after finding a guest's location."""
    client = poll_a_site(monkeypatch, server, read_app_settings=False)
    await client.refresh()

    await client.refresh_app_settings()

    assert server.asked[0] == "location"
    libbi = client.devices[LIBBI]
    assert libbi.charge_from_grid is True
    assert libbi.charge_target == 5
    assert libbi.export_margin == 150
    assert client.devices[ZAPPI].export_margin == 150


async def test_app_settings_are_not_read_on_every_call(monkeypatch, server):
    """Callers can ask after every poll: the app gets a request every 5 minutes."""
    client = poll_a_site(monkeypatch, server, read_app_settings=False)
    await client.refresh()
    await client.refresh_app_settings()
    asked = list(server.asked)

    await client.refresh_app_settings()

    assert server.asked == asked


async def test_a_failed_location_does_not_stop_the_settings(
    monkeypatch, server, caplog
):
    """Only a guest needs the location, so the others still get their settings."""
    server.location_error = MyenergiException(500)
    client = poll_a_site(monkeypatch, server, read_app_settings=False)
    await client.refresh()

    await client.refresh_app_settings()

    assert client.devices[LIBBI].charge_target == 5
    assert "Could not fetch the location of the account" in caplog.text


async def test_a_device_that_is_gone_is_not_asked_for(monkeypatch, server):
    """The app settings of a device that stopped reporting are not read."""
    client = poll_a_site(monkeypatch, server, read_app_settings=False)
    await client.refresh()
    monkeypatch.setattr("pymyenergi.libbi.Libbi.is_gone", True)

    await client.refresh_app_settings()

    assert server.asked == ["location", f"margin {ZAPPI}"]


async def test_without_an_app_login_nothing_is_asked(monkeypatch, server):
    """The app settings stay unknown."""
    server.app_password = None
    client = poll_a_site(monkeypatch, server, read_app_settings=False)
    await client.refresh()

    await client.refresh_app_settings()

    assert server.asked == []
    assert client.devices[LIBBI].charge_target is None


async def test_refresh_reads_the_app_settings_by_default(monkeypatch, server):
    """Nothing changes for callers that do not use the option."""
    client = poll_a_site(monkeypatch, server)

    await client.refresh()

    assert client.devices[LIBBI].charge_target == 5
    assert client.devices[ZAPPI].export_margin == 150
    assert "location" not in server.asked


@pytest.mark.parametrize(
    ("setting", "request_part", "sent", "chosen", "in_app"),
    [
        ("charge_from_grid", "LibbiMode", False, False, True),
        ("charge_target", "LibbiChargeSetup", 8000, 8, 5),
        ("export_margin", f"margin {LIBBI}", 300, 300, 150),
    ],
)
async def test_a_change_during_a_read_is_kept(
    monkeypatch, server, clock, setting, request_part, sent, chosen, in_app
):
    """The answer that was on its way is older than the choice; the next read counts."""
    client = poll_a_site(monkeypatch, server, read_app_settings=False)
    await client.refresh()
    libbi = client.devices[LIBBI]
    server.during = request_part, lambda: getattr(libbi, f"set_{setting}")(sent)

    await client.refresh_app_settings()

    assert getattr(libbi, setting) == chosen

    server.during = None, None
    clock[0] += 300
    await client.refresh_app_settings()

    assert getattr(libbi, setting) == in_app


async def test_a_change_does_not_hold_back_other_settings(monkeypatch, server):
    """Only the changed setting ignores an answer that was on its way."""
    client = poll_a_site(monkeypatch, server, read_app_settings=False)
    await client.refresh()
    libbi = client.devices[LIBBI]
    server.during = "LibbiMode", lambda: libbi.set_export_margin(300)

    await client.refresh_app_settings()

    assert libbi.charge_from_grid is True
