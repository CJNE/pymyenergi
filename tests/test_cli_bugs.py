from argparse import Namespace
from unittest.mock import AsyncMock
from unittest.mock import patch

import pytest

from pymyenergi.cli import main
from pymyenergi.client import MyenergiClient
from pymyenergi.eddi import Eddi
from pymyenergi.hub import Hub
from pymyenergi.libbi import Libbi
from pymyenergi.zappi import Zappi

from . import FakeAppLogin


class Conn(FakeAppLogin):
    username = "10000000"
    app_email = None
    app_password = None

    def __init__(self):
        self.sent = []

    async def get(self, url, data=None, oauth=False):
        self.sent.append(url)
        if url.startswith("/cgi-jstatus-"):
            return {"zappi": [{"sno": 10000001, "zmo": 1}]}
        if url.startswith("/cgi-boost-time-"):
            return {}
        return {"status": 0}


async def run_zappi(action, arg):
    """Run one `myenergi zappi` command against a fake hub; return what was sent."""
    conn = Conn()
    args = Namespace(
        version=False,
        command="zappi",
        action=action,
        arg=[arg],
        serial=10000001,
        username="10000000",
        password="key",
        app_email="",
        app_password="",
        skip_oauth=True,
        debug=False,
        json=False,
    )
    client = AsyncMock()
    with (
        patch("pymyenergi.cli.Connection", return_value=conn),
        patch("pymyenergi.cli.MyenergiClient", return_value=client),
    ):
        try:
            await main(args)
        finally:
            commands = [
                url
                for url in conn.sent
                if not url.startswith(("/cgi-jstatus-", "/cgi-boost-time-"))
            ]
            run_zappi.commands = commands
    return commands


@pytest.mark.parametrize(
    ("action", "arg", "message"),
    [
        ("mode", "none", "one of Fast, Eco, Eco+, Stopped"),
        ("priority", "high", "A priority must be specified"),
        ("mingreen", "lots", "A minimum green level must be provided"),
        ("mingreen", "101", "0-100"),
    ],
)
@pytest.mark.asyncio
async def test_a_wrong_argument_is_explained_and_nothing_is_sent(action, arg, message):
    """The user gets one line, not a traceback or a command the Zappi cannot use."""
    with pytest.raises(SystemExit) as exit_:
        await run_zappi(action, arg)

    assert message in str(exit_.value)
    assert run_zappi.commands == []


@pytest.mark.asyncio
async def test_the_library_refuses_the_mode_none():
    """'None' is a placeholder in the mode list, not a mode."""
    conn = Conn()

    with pytest.raises(ValueError, match="Fast, Eco"):
        await Zappi(conn, 10000001).set_charge_mode("None")

    assert conn.sent == []


def test_tariff_view_keeps_the_decimals_of_a_price():
    """7.5p is not 7p."""
    hub = Hub(Conn())
    band = {"fromMinutes": 0, "toMinutes": 1440, "price": 7.5}
    hub.energy_setup = [{"days": [0], "tariffs": [band]}]

    assert "7.5p" in hub.show_tariff()


@pytest.mark.parametrize("device", [Zappi, Eddi, Libbi])
def test_show_prints_energy_only_when_it_was_read(device):
    """Energy is in kWh, and there is no line without a value."""
    shown = device(Conn(), 10000001, {"ectt1": "Grid", "ectp1": 1})
    assert "Energy" not in shown.show()

    shown.history_data = {"ct_grid": 1.5}
    assert "Energy ct_grid 1.5kWh" in shown.show()


def test_libbi_inverter_size_is_a_power():
    """An inverter is rated in kW, not kWh."""
    libbi = Libbi(Conn(), 10000001, {"mic": 5000})

    assert "Inverter size: 5.0kW\n" in libbi.show()


def test_tariff_view_copes_with_a_day_without_bands():
    """An empty block still prints."""
    hub = Hub(Conn())
    hub.energy_setup = [{"days": [0], "tariffs": []}]

    assert "Days: Sun" in hub.show_tariff()


def test_tariff_view_stays_aligned_with_a_long_price():
    """A price wider than the column must not push its row out of line."""
    hub = Hub(Conn())
    bands = [
        {"fromMinutes": 0, "toMinutes": 720, "price": 7.5},
        {"fromMinutes": 720, "toMinutes": 1440, "price": 27.55},
    ]
    hub.energy_setup = [{"days": [0], "tariffs": bands}]

    lines = hub.show_tariff().splitlines()

    table = [line for line in lines if "|" in line]
    assert len({line.rindex("|") for line in table}) == 1


@pytest.mark.asyncio
async def test_overview_leaves_out_energy_that_was_not_read():
    """A device without history, a gone one for example, prints no None."""
    client = MyenergiClient(Conn())
    client._keys = {}
    client.devices = {1: Zappi(Conn(), 1, {"sno": 1, "ectt1": "Grid", "ectp1": 1})}
    client.get_devices = AsyncMock(return_value=list(client.devices.values()))
    client.refresh_history_today = AsyncMock()

    out = await client.show()

    assert "Zappi" in out
    assert "NonekWh today" not in out.split("Devices:")[1]


def test_the_remaining_boost_time_of_an_eddi_is_in_seconds():
    """The Eddi sends the time in seconds, so it must not read as minutes."""
    eddi = Eddi(Conn(), 10000001, {"bsm": 1, "rbt": 1200})

    assert "Boosting, 1200 seconds left" in eddi.show()
