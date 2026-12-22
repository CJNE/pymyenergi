"""Check the `myenergi` command line, with the myenergi cloud replaced."""

import asyncio
import json
import sys
from argparse import Namespace
from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from pymyenergi.cli import cli
from pymyenergi.cli import main


def arguments(command, action=None, arg=(), serial="24047164"):
    """The arguments `myenergi <command> <action> <arg>` would give."""
    return Namespace(
        version=False,
        username="10000000",
        password="key",
        app_email="",
        app_password="",
        skip_oauth=True,
        debug=False,
        json=False,
        command=command,
        action=action,
        arg=list(arg),
        serial=serial,
    )


@pytest.fixture(name="libbi")
def libbi_fixture():
    """A Libbi that the CLI finds; its settings can be told to fail."""
    device = MagicMock()
    device.set_charge_from_grid = AsyncMock(return_value=True)
    device.set_charge_target = AsyncMock(return_value=True)
    with (
        patch("pymyenergi.cli.Connection"),
        patch("pymyenergi.cli.MyenergiClient"),
        patch("pymyenergi.cli.device_factory", return_value=device),
    ):
        device.refresh = AsyncMock()
        yield device


@pytest.mark.asyncio
async def test_unknown_command_is_refused_before_asking_for_a_login():
    """A command that does not exist exits at once, without prompting for credentials."""
    args = arguments("nonsense")
    args.username = None

    with patch("builtins.input", side_effect=AssertionError("asked for a login")):
        with pytest.raises(SystemExit) as exit_:
            await main(args)

    assert "Dont know what to do" in str(exit_.value)


@pytest.mark.asyncio
async def test_charge_from_grid_reports_a_refused_change(libbi, capsys):
    """Without an app login the Libbi refuses; the CLI must not claim it worked."""
    libbi.set_charge_from_grid.return_value = False

    await main(arguments("libbi", "chargefromgrid", ["true"]))

    out = capsys.readouterr().out
    assert "Could not set charge from grid" in out
    assert "was set to" not in out


@pytest.mark.asyncio
async def test_charge_target_reports_a_refused_change(libbi, capsys):
    """Same for the charge target."""
    libbi.set_charge_target.return_value = False

    await main(arguments("libbi", "chargetarget", ["10200"]))

    out = capsys.readouterr().out
    assert "Could not set charge target" in out
    assert "was set to" not in out


@pytest.mark.asyncio
async def test_charge_from_grid_and_target_confirm_when_they_work(libbi, capsys):
    """When the Libbi accepts the change, the CLI says so."""
    await main(arguments("libbi", "chargefromgrid", ["true"]))
    await main(arguments("libbi", "chargetarget", ["10200"]))

    out = capsys.readouterr().out
    assert "Charge from grid was set to True" in out
    assert "Charge target was set to 10200Wh" in out


def test_cli_starts_without_an_event_loop():
    """The command works where no event loop exists yet (Python 3.14 has none by default)."""
    asyncio.set_event_loop(None)  # what Python 3.14 starts with
    with patch.object(sys, "argv", ["myenergi", "--version"]):
        with pytest.raises(SystemExit) as exit_:
            cli()

    assert exit_.value.code == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("command", ["zappi", "libbi"])
async def test_export_margin_is_set_from_the_command_line(command, libbi, capsys):
    """`myenergi <device> exportmargin 300` sets the margin and says so."""
    libbi.set_export_margin = AsyncMock(return_value=True)

    await main(arguments(command, "exportmargin", ["300"]))

    libbi.set_export_margin.assert_awaited_once_with("300")
    assert "Export margin was set to 300W" in capsys.readouterr().out


@pytest.fixture(name="hub")
def hub_fixture():
    """The hub of a CLI run, with a tariff on the account."""
    hub = MagicMock()
    hub.refresh_tariff = AsyncMock()
    hub.get_tariff = AsyncMock(return_value=[{"days": [0], "default_price": 15}])
    hub.set_tariff = AsyncMock(return_value=True)
    hub.energy_provider = {"energyProvider": "Octopus"}
    hub.show_tariff.return_value = "Provider: Octopus"
    client = MagicMock()
    client.hub = hub
    with (
        patch("pymyenergi.cli.Connection"),
        patch("pymyenergi.cli.MyenergiClient", return_value=client),
    ):
        yield hub


@pytest.mark.asyncio
async def test_tariff_show_prints_the_tariff(hub, capsys):
    """`myenergi tariff show` reads the tariff of the hub and prints it."""
    await main(arguments("tariff", "show", serial=None))

    hub.refresh_tariff.assert_awaited_once()
    assert "Provider: Octopus" in capsys.readouterr().out


@pytest.mark.asyncio
async def test_tariff_show_as_json_prints_what_set_accepts(hub, capsys):
    """With --json the output is the tariff in the format `tariff set` takes."""
    args = arguments("tariff", "show", serial=None)
    args.json = True

    await main(args)

    assert json.loads(capsys.readouterr().out) == [{"days": [0], "default_price": 15}]


@pytest.mark.asyncio
async def test_tariff_show_without_an_app_login_says_so(hub):
    """With nothing to show the command exits with a message."""
    hub.energy_provider = None

    with pytest.raises(SystemExit) as exit_:
        await main(arguments("tariff", "show", serial=None))

    assert "app login" in str(exit_.value)


@pytest.mark.asyncio
async def test_tariff_set_saves_the_tariff(hub, capsys):
    """`myenergi tariff set <json>` reads the current setup, then saves the new one."""
    await main(arguments("tariff", "set", arg=["[]"], serial=None))

    hub.refresh_tariff.assert_awaited_once()
    hub.set_tariff.assert_awaited_once_with("[]")
    assert "Tariff was updated" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("word", "value"), [("true", True), ("false", False), ("False", False)]
)
@pytest.mark.asyncio
async def test_libbi_charge_from_grid_is_passed_as_a_bool(libbi, word, value):
    """The word false reaches the Libbi as False: as text it would count as on."""
    await main(arguments("libbi", "chargefromgrid", arg=[word]))

    libbi.set_charge_from_grid.assert_awaited_once()
    assert libbi.set_charge_from_grid.await_args.args[0] is value


@pytest.mark.asyncio
async def test_libbi_charge_target_is_passed_as_a_number(libbi):
    """The Libbi keeps the target and divides it by 1000, so it needs a number."""
    await main(arguments("libbi", "chargetarget", arg=["10200"]))

    libbi.set_charge_target.assert_awaited_once_with(10200)


@pytest.mark.asyncio
@pytest.mark.parametrize("command", ["zappi", "libbi"])
async def test_show_of_one_device_reads_the_app_settings(command, libbi):
    """`myenergi <device> -s <serial> show` reads the app settings, so the export margin is shown."""
    libbi.refresh_extra = AsyncMock()

    await main(arguments(command, "show"))

    libbi.refresh_extra.assert_awaited_once()
