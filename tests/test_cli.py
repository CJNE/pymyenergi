"""Check the `myenergi` command line, with the myenergi cloud replaced."""

import asyncio
import json
import logging
import sys
from argparse import Namespace
from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from pymyenergi.cli import cli
from pymyenergi.cli import main
from pymyenergi.exceptions import MyenergiException
from pymyenergi.exceptions import UnsupportedCommand
from pymyenergi.exceptions import WrongAppCredentials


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

    with pytest.raises(SystemExit) as exit_:
        await main(arguments("libbi", "chargefromgrid", ["true"]))

    assert "Could not set charge from grid" in str(exit_.value)
    assert "was set to" not in capsys.readouterr().out


@pytest.mark.asyncio
async def test_charge_target_reports_a_refused_change(libbi, capsys):
    """Same for the charge target."""
    libbi.set_charge_target.return_value = False

    with pytest.raises(SystemExit) as exit_:
        await main(arguments("libbi", "chargetarget", ["10200"]))

    assert "Could not set charge target" in str(exit_.value)
    assert "was set to" not in capsys.readouterr().out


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

    libbi.set_export_margin.assert_awaited_once_with(300)
    assert "Export margin was set to 300W" in capsys.readouterr().out


def test_the_tariff_can_only_be_shown(capsys):
    """`myenergi tariff set` is gone; the tariff is changed in the myenergi app."""
    with patch.object(sys, "argv", ["myenergi", "tariff", "set", "[]"]):
        with pytest.raises(SystemExit) as exit_:
            cli()

    assert exit_.value.code == 2
    assert "invalid choice: 'set'" in capsys.readouterr().err


@pytest.fixture(name="hub")
def hub_fixture():
    """The hub of a CLI run, with a tariff on the account."""
    hub = MagicMock()
    hub.refresh_tariff = AsyncMock()
    hub.get_tariff = AsyncMock(return_value=[{"days": [0], "default_price": 15}])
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
async def test_tariff_show_as_json(hub, capsys):
    """With --json the output is the tariff as JSON."""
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


@pytest.mark.asyncio
async def test_zappi_unlock_sends_the_unlock(libbi, capsys):
    """`myenergi zappi unlock` unlocks the Zappi and says so."""
    libbi.unlock = AsyncMock(return_value=True)

    await main(arguments("zappi", "unlock"))

    libbi.unlock.assert_awaited_once_with()
    assert "unlocked" in capsys.readouterr().out


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["boost", "smart-boost"])
async def test_zappi_boost_without_arguments_explains_what_is_needed(action, libbi):
    """A missing amount (or time) gives a message, not an IndexError."""
    libbi.start_boost = AsyncMock(return_value=True)
    libbi.start_smart_boost = AsyncMock(return_value=True)

    with pytest.raises(SystemExit) as exit_:
        await main(arguments("zappi", action))

    assert "must be specified" in str(exit_.value)
    libbi.start_boost.assert_not_awaited()
    libbi.start_smart_boost.assert_not_awaited()


@pytest.mark.asyncio
async def test_zappi_smart_boost_without_a_time_explains_what_is_needed(libbi):
    """Smart boost needs both an amount and a time."""
    libbi.start_smart_boost = AsyncMock(return_value=True)

    with pytest.raises(SystemExit) as exit_:
        await main(arguments("zappi", "smart-boost", ["10"]))

    assert "must be specified" in str(exit_.value)
    libbi.start_smart_boost.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("command", "action", "arg", "method"),
    [
        ("zappi", "boost", ["10"], "start_boost"),
        ("zappi", "smart-boost", ["10", "07:00"], "start_smart_boost"),
        ("eddi", "boost", ["heater1", "30"], "manual_boost"),
        ("zappi", "priority", ["1"], "set_priority"),
        ("eddi", "priority", ["1"], "set_priority"),
        ("eddi", "heaterpriority", ["heater1"], "set_heater_priority"),
    ],
)
async def test_refused_action_exits_with_an_error(
    command, action, arg, method, libbi, capsys
):
    """When the device refuses, the command exits non-zero and does not claim success."""
    setattr(libbi, method, AsyncMock(return_value=False))

    with pytest.raises(SystemExit) as exit_:
        await main(arguments(command, action, arg))

    assert isinstance(exit_.value.code, str)
    assert "Could not" in exit_.value.code
    assert capsys.readouterr().out == ""


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("action", "arg", "method"),
    [
        ("mode", ["Stopped"], "set_charge_mode"),
        ("stop", [], "stop_charge"),
        ("boost", ["10"], "start_boost"),
        ("smart-boost", ["10", "07:00"], "start_smart_boost"),
    ],
)
async def test_unsupported_action_exits_with_the_reason(
    action, arg, method, libbi, capsys
):
    """A command the device ignores ends with one line saying so, not a traceback."""
    error = UnsupportedCommand("This device does not support this command")
    setattr(libbi, method, AsyncMock(side_effect=error))

    with pytest.raises(SystemExit) as exit_:
        await main(arguments("zappi", action, arg))

    assert exit_.value.code == "This device does not support this command"
    assert capsys.readouterr().out == ""


@pytest.mark.asyncio
async def test_export_margin_refused_with_an_app_login_does_not_blame_the_login(
    libbi,
):
    """If the app refuses the margin, the message must not say the login is missing."""
    libbi.set_export_margin = AsyncMock(return_value=False)
    args = arguments("zappi", "exportmargin", ["300"])
    args.skip_oauth = False
    args.app_email = "me@example.com"
    args.app_password = "secret"

    with (
        patch("pymyenergi.cli.Connection", return_value=AsyncMock()),
        pytest.raises(SystemExit) as exit_,
    ):
        await main(args)

    assert "Could not set the export margin" in str(exit_.value)
    assert "required" not in str(exit_.value)


@pytest.mark.asyncio
async def test_export_margin_refused_without_an_app_login_says_a_login_is_needed(
    libbi,
):
    """Without an app login, the message points at the login."""
    libbi.set_export_margin = AsyncMock(return_value=False)

    with pytest.raises(SystemExit) as exit_:
        await main(arguments("zappi", "exportmargin", ["300"]))

    assert "App credentials are required" in str(exit_.value)


@pytest.mark.asyncio
async def test_export_margin_refused_after_typing_the_app_login_at_the_prompt(libbi):
    """A login typed at the prompt counts, so the message does not ask for one."""
    libbi.set_export_margin = AsyncMock(return_value=False)
    args = arguments("zappi", "exportmargin", ["300"])
    args.skip_oauth = False

    with (
        patch("pymyenergi.cli.Connection", return_value=AsyncMock()),
        patch("builtins.input", return_value="me@example.com"),
        patch("pymyenergi.cli.getpass", return_value="secret"),
        pytest.raises(SystemExit) as exit_,
    ):
        await main(args)

    assert "the app refused it" in str(exit_.value)


@pytest.mark.asyncio
async def test_export_margin_with_skip_oauth_says_a_login_is_needed(libbi):
    """`--skip-oauth` ignores a configured app login, so the message says one is needed."""
    libbi.set_export_margin = AsyncMock(return_value=False)
    args = arguments("zappi", "exportmargin", ["300"])
    args.app_email = "me@example.com"
    args.app_password = "secret"

    with pytest.raises(SystemExit) as exit_:
        await main(args)

    assert "App credentials are required" in str(exit_.value)


@pytest.mark.asyncio
async def test_a_refused_app_login_is_explained():
    """A wrong app password gives one line, not a traceback."""
    refused = WrongAppCredentials("APP_LOGIN_REFUSED")

    with (
        patch("pymyenergi.cli.Connection", side_effect=refused),
        pytest.raises(SystemExit) as exit_,
    ):
        await main(arguments("zappi", "show"))

    assert exit_.value.code == "Wrong app email or password (APP_LOGIN_REFUSED)"


@pytest.mark.asyncio
async def test_an_eddi_target_may_have_capitals():
    """Capitals do not matter, as for the modes."""
    eddi = AsyncMock()

    with (
        patch("pymyenergi.cli.Connection"),
        patch("pymyenergi.cli.device_factory", return_value=eddi),
    ):
        await main(arguments("eddi", "boost", ["Heater1", "20"]))

    eddi.manual_boost.assert_awaited_once_with("heater1", 20)


def app_login(command, action, arg=()):
    """Arguments with an app login"""
    args = arguments(command, action, arg)
    args.skip_oauth = False
    args.app_email = "me@example.com"
    args.app_password = "secret"
    return args


@pytest.mark.asyncio
async def test_a_hub_command_works_while_the_app_server_is_down(libbi, capsys):
    """Stopping a charge only needs the hub."""
    libbi.stop_charge = AsyncMock()
    conn = AsyncMock()
    conn.find_location.side_effect = MyenergiException(503)

    with patch("pymyenergi.cli.Connection", return_value=conn) as connection:
        await main(app_login("zappi", "stop"))

    libbi.stop_charge.assert_awaited_once_with()
    # The login itself may fail too, so it waits until the app is needed
    assert connection.call_args.kwargs == {"lazy_app_login": True}
    output = capsys.readouterr()
    assert "Charging was stopped" in output.out
    assert "SERVICE_MAINTENANCE" in output.err


@pytest.mark.asyncio
async def test_a_wrong_app_password_still_ends_the_command(libbi):
    """The user can correct it, so it is not only a warning."""
    libbi.stop_charge = AsyncMock()
    conn = AsyncMock()
    conn.find_location.side_effect = WrongAppCredentials("APP_LOGIN_REFUSED")

    with (
        patch("pymyenergi.cli.Connection", return_value=conn),
        pytest.raises(SystemExit) as exit_,
    ):
        await main(app_login("zappi", "stop"))

    assert "Wrong app email or password" in exit_.value.code
    libbi.stop_charge.assert_not_awaited()


@pytest.mark.asyncio
async def test_an_action_without_a_device_fails():
    """A script must not think that a command was sent when there is no such device."""
    client = MagicMock(get_devices=AsyncMock(return_value=[]))

    with (
        patch("pymyenergi.cli.Connection"),
        patch("pymyenergi.cli.MyenergiClient", return_value=client),
        pytest.raises(SystemExit) as exit_,
    ):
        await main(arguments("zappi", "stop", serial=None))

    assert exit_.value.code == "No zappi found"


def test_a_password_in_the_config_file_may_hold_a_percent_sign(tmp_path, monkeypatch):
    """ConfigParser gives % a meaning of its own unless it is told not to."""
    (tmp_path / ".myenergi.cfg").write_text("[hub]\nserial=1\napp_password=ab%12\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["myenergi", "overview"])

    with patch("pymyenergi.cli.main", new=MagicMock()) as run, patch("asyncio.run"):
        cli()

    assert run.call_args.args[0].app_password == "ab%12"


@pytest.mark.asyncio
async def test_debug_leaves_the_logs_of_other_libraries_off(libbi):
    """httpx logs whole addresses, with the serial numbers that this library hides."""
    libbi.stop_charge = AsyncMock()
    args = arguments("zappi", "stop")
    args.debug = True

    try:
        await main(args)
        assert logging.getLogger("pymyenergi").isEnabledFor(logging.DEBUG)
        assert not logging.getLogger("httpx").isEnabledFor(logging.INFO)
    finally:
        logging.getLogger("pymyenergi").setLevel(logging.NOTSET)
        logging.root.setLevel(logging.WARNING)
