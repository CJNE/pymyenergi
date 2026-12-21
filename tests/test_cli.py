"""Check the `myenergi` command line, with the myenergi cloud replaced."""

import asyncio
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
async def test_libbi_export_margin_is_set_from_the_command_line(libbi, capsys):
    """`myenergi libbi exportmargin 300` sets the margin and says so."""
    libbi.set_export_margin = AsyncMock(return_value=True)

    await main(arguments("libbi", "exportmargin", ["300"]))

    libbi.set_export_margin.assert_awaited_once_with("300")
    assert "Export margin was set to 300W" in capsys.readouterr().out
