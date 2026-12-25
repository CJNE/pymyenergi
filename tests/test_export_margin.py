"""The export margin, shared by the Zappi and the Libbi (pymyenergi/export_margin.py)."""

import pytest

from pymyenergi.client import MyenergiClient
from pymyenergi.exceptions import MyenergiException
from pymyenergi.libbi import Libbi
from pymyenergi.zappi import Zappi

from . import FakeAppLogin

pytestmark = pytest.mark.asyncio

SERIAL = 16042300


class FakeConnection(FakeAppLogin):
    """Answers the export margin calls, and the other app reads a Libbi makes."""

    def __init__(self, app_email="a@b.c", app_password="pw"):
        self.app_email = app_email
        self.app_password = app_password
        self.hub_id = ""
        self.calls = []
        self.settings = {"config": {"exportMargin": 150, "minGreenLevel": 100}}
        self.post_reply = {"success": True, "commandId": "abc"}

    async def get(self, url, data=None, oauth=False):
        if "LibbiMode" in url:
            return {"content": {str(SERIAL): True}}
        return {"content": {"energyTarget": 5000}}

    async def trpc_get(self, procedure, payload):
        self.calls.append((procedure, payload))
        if isinstance(self.settings, Exception):
            raise self.settings
        return self.settings

    async def trpc_post(self, procedure, payload):
        self.calls.append((procedure, payload))
        return self.post_reply


@pytest.fixture(name="device_class", params=[Zappi, Libbi])
def device_class_fixture(request):
    """Every test runs once for each device that has an export margin."""
    return request.param


def make_device(device_class, connection):
    return device_class(connection, SERIAL, {"sno": SERIAL})


async def test_get_and_set(device_class):
    """refresh_extra reads the export margin; a confirmed change is remembered."""
    conn = FakeConnection()
    device = make_device(device_class, conn)
    await device.refresh_extra()
    assert device.export_margin == 150
    assert conn.calls == [
        (
            "device.userDeviceSettings.getSettings",
            {"deviceSerialNo": str(SERIAL)},
        )
    ]

    assert await device.set_export_margin(300)

    assert device.export_margin == 300
    assert conn.calls[-1] == (
        "device.userDeviceSettings.setSettings",
        {"deviceSerialNo": str(SERIAL), "config": {"exportMargin": 300}},
    )


@pytest.mark.parametrize("reply", [{"success": False}, {}, None])
async def test_change_not_confirmed_by_the_app_is_not_set(device_class, reply):
    """If the app does not answer success: true the change is reported as failed."""
    conn = FakeConnection()
    device = make_device(device_class, conn)
    await device.refresh_extra()
    conn.post_reply = reply

    assert not await device.set_export_margin(300)
    assert device.export_margin == 150


@pytest.mark.parametrize("value", [-50, 10050, 75])
async def test_validation(device_class, value):
    """Only 0-10000 W in steps of 50 is accepted."""
    device = make_device(device_class, FakeConnection())
    with pytest.raises(ValueError):
        await device.set_export_margin(value)


async def test_without_app_credentials(device_class):
    """Without the app login nothing is read or sent."""
    conn = FakeConnection(None, None)
    device = make_device(device_class, conn)
    await device.refresh_extra()

    assert device.export_margin is None
    assert not await device.set_export_margin(100)
    assert conn.calls == []


async def test_failed_read_leaves_it_unknown(device_class):
    """A failed app settings read is logged and does not raise."""
    conn = FakeConnection()
    conn.settings = MyenergiException("CONNECTION_ERROR")
    device = make_device(device_class, conn)

    await device.refresh_extra()

    assert device.export_margin is None


async def test_failed_read_keeps_the_last_value(device_class, clock):
    """A later failed read does not throw away the margin already known."""
    conn = FakeConnection()
    device = make_device(device_class, conn)
    await device.refresh_extra()
    conn.settings = MyenergiException("CONNECTION_ERROR")
    clock[0] += 300

    await device.refresh_extra()

    assert len(conn.calls) == 2
    assert device.export_margin == 150


async def test_read_at_most_every_five_minutes(device_class, clock):
    """Every poll calls refresh_extra, but the margin is only read every 5 minutes."""
    conn = FakeConnection()
    device = make_device(device_class, conn)
    await device.refresh_extra()
    conn.settings = {"config": {"exportMargin": 200}}

    clock[0] += 299
    await device.refresh_extra()
    assert len(conn.calls) == 1
    assert device.export_margin == 150

    clock[0] += 1
    await device.refresh_extra()
    assert len(conn.calls) == 2
    assert device.export_margin == 200


async def test_failed_read_is_not_repeated_on_the_next_poll(device_class, clock):
    """A broken app server is asked again after 5 minutes, not on every poll."""
    conn = FakeConnection()
    conn.settings = MyenergiException("CONNECTION_ERROR")
    device = make_device(device_class, conn)

    await device.refresh_extra()
    await device.refresh_extra()

    assert len(conn.calls) == 1


async def test_failing_read_warns_once(device_class, clock, caplog):
    """A broken app server is reported once, and again only after it recovered."""
    conn = FakeConnection()
    device = make_device(device_class, conn)
    conn.settings = MyenergiException("CONNECTION_ERROR")
    for _ in range(2):
        await device.refresh_extra()
        clock[0] += 300
    assert caplog.text.count("Could not fetch the export margin") == 1

    conn.settings = {"config": {"exportMargin": 150}}
    await device.refresh_extra()
    clock[0] += 300
    conn.settings = MyenergiException("CONNECTION_ERROR")
    await device.refresh_extra()

    assert caplog.text.count("Could not fetch the export margin") == 2


@pytest.mark.parametrize("settings", [[], 5, "x", {"config": []}, {"config": 5}])
async def test_settings_of_the_wrong_type_are_ignored(device_class, settings):
    """Anything but a dict with a dict `config` leaves the margin unknown."""
    conn = FakeConnection()
    conn.settings = settings
    device = make_device(device_class, conn)

    await device.refresh_extra()

    assert device.export_margin is None


async def test_show_prints_it(device_class):
    """show() prints the export margin, or says it is unavailable."""
    device = make_device(device_class, FakeConnection())
    assert "Export margin: <unavailable>" in device.show()

    await device.refresh_extra()

    assert "Export margin: 150W" in device.show()


def test_app_read_due_is_still_there(clock):
    """Released in 0.3.3, so callers may import it."""
    from pymyenergi.export_margin import app_read_due

    assert app_read_due(None)
    assert not app_read_due(clock[0] - 299)
    assert app_read_due(clock[0] - 300)


def poll_a_site(monkeypatch, conn, device_class, **options):
    """Return a client whose hub reports one device of this class."""
    client = MyenergiClient(conn, **options)
    kind = device_class.__name__.lower()

    async def fetch_data():
        return {"devices": [{kind: [{"sno": SERIAL}]}], "keys": {}}

    monkeypatch.setattr(client, "fetch_data", fetch_data)
    return client


async def test_client_reads_it_by_default(device_class, monkeypatch):
    """A refresh of the client reads the export margin, as it always did."""
    conn = FakeConnection()
    client = poll_a_site(monkeypatch, conn, device_class)

    await client.refresh()

    assert len(conn.calls) == 1
    assert client.devices[SERIAL].export_margin == 150


async def test_client_can_leave_it_out(device_class, monkeypatch):
    """A caller that does not use the export margin does not wait for the app server."""
    conn = FakeConnection()
    client = poll_a_site(monkeypatch, conn, device_class, read_export_margin=False)

    await client.refresh()

    assert conn.calls == []
    assert client.devices[SERIAL].export_margin is None


async def test_leaving_it_out_keeps_the_other_libbi_settings(monkeypatch):
    """The charge target and charging from the grid are still read."""
    client = poll_a_site(monkeypatch, FakeConnection(), Libbi, read_export_margin=False)

    await client.refresh()

    libbi = client.devices[SERIAL]
    assert libbi.charge_from_grid is True
    assert libbi.charge_target == 5
