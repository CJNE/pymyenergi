"""The `myenergi` command."""

import argparse
import asyncio
import configparser
import json
import logging
import os
import sys
from argparse import Namespace
from collections.abc import Iterable
from getpass import getpass
from pathlib import Path
from typing import Any

from pymyenergi.base_device import BaseDevice
from pymyenergi.client import MyenergiClient
from pymyenergi.client import device_factory
from pymyenergi.connection import Connection
from pymyenergi.eddi import BOOST_TARGETS
from pymyenergi.eddi import EDDI_MODES
from pymyenergi.eddi import Eddi
from pymyenergi.exceptions import MyenergiException
from pymyenergi.exceptions import WrongAppCredentials
from pymyenergi.exceptions import WrongCredentials
from pymyenergi.hub import Hub
from pymyenergi.libbi import LIBBI_MODES
from pymyenergi.libbi import Libbi
from pymyenergi.zappi import CHARGE_MODES
from pymyenergi.zappi import Zappi

from . import DEVICE_TYPES
from . import EDDI
from . import HARVI
from . import LIBBI
from . import ZAPPI

# The actions of each kind of device, handled in device_action
DEVICE_ACTIONS = {
    ZAPPI: [
        "show",
        "energy",
        "stop",
        "mode",
        "boost",
        "smart-boost",
        "mingreen",
        "exportmargin",
        "priority",
        "unlock",
        "cancel-delay",
    ],
    EDDI: ["show", "energy", "mode", "boost", "heaterpriority", "priority"],
    HARVI: ["show"],
    LIBBI: [
        "show",
        "mode",
        "priority",
        "energy",
        "chargefromgrid",
        "chargetarget",
        "exportmargin",
    ],
}

logging.basicConfig()
logging.root.setLevel(logging.WARNING)


async def tariff_command(hub: Hub, args: Namespace) -> None:
    """`myenergi tariff show`"""
    await hub.refresh_tariff()
    if hub.energy_provider is None:
        sys.exit("No tariff found (an app login is needed)")
    if not args.json:
        print(hub.show_tariff())
        return
    tariff = await hub.get_tariff()
    if tariff is None:
        sys.exit("No tariff is set up")
    print(json.dumps(tariff, indent=2))


def print_json(data: Any) -> None:
    """Print data as indented JSON"""
    print(json.dumps(data, indent=2))


def one_of(names: Iterable[str], args: Namespace, what: str) -> str:
    """The first argument in lower case. Exits unless it is one of `names`."""
    if not args.arg or args.arg[0].lower() not in [name.lower() for name in names]:
        sys.exit(f"{what} must be specified, one of {', '.join(names)}")
    return args.arg[0].lower()


def number(args: Namespace, message: str, position: int = 0) -> int:
    """An argument as a whole number. Exits with `message` if it is not one."""
    if len(args.arg) <= position or not args.arg[position].isdecimal():
        sys.exit(message)
    return int(args.arg[position])


async def device_action(device: Any, args: Namespace, has_app_login: bool) -> None:
    """Run `myenergi <zappi|eddi|harvi|libbi> <action>` on one device.

    The argument parser only lets through the actions that a kind of device has,
    which is why `device` needs no narrower type.
    """
    if args.action == "show":
        if args.json:
            print_json(device.data)
        else:
            print(device.show())
    elif args.action == "energy":
        energy = await device.energy_today(args.json)
        if args.json:
            print_json(energy)
        else:
            for key, kwh in energy.items():
                print(f"{key}: {kwh}kWh")
    elif args.action == "priority":
        priority = number(args, "A priority must be specified, a number")
        if not await device.set_priority(priority):
            sys.exit("Could not set device priority")
        print(f"Device priority was set to {priority}")
    elif args.action == "exportmargin":
        margin = number(args, "The export margin must be specified in W")
        if not await device.set_export_margin(margin):
            if not has_app_login:
                sys.exit("App credentials are required to set the export margin")
            sys.exit("Could not set the export margin, the app refused it")
        print(f"Export margin was set to {margin}W")
    elif args.command == ZAPPI:
        await zappi_action(device, args)
    elif args.command == EDDI:
        await eddi_action(device, args)
    elif args.command == LIBBI:
        await libbi_action(device, args)


async def zappi_action(zappi: Zappi, args: Namespace) -> None:
    """The actions that only a Zappi has"""
    if args.action == "stop":
        await zappi.stop_charge()
        print("Charging was stopped")
    elif args.action == "mode":
        # The first charge mode is the placeholder "None"
        mode = one_of(CHARGE_MODES[1:], args, "A mode")
        await zappi.set_charge_mode(mode)
        print(f"Charging was set to {mode.capitalize()}")
    elif args.action == "mingreen":
        level = number(args, "A minimum green level must be provided, 0-100")
        await zappi.set_minimum_green_level(level)
        print(f"Minimum green level was set to {level}")
    elif args.action == "boost":
        amount = number(args, "The boost amount must be specified, in whole kWh")
        if not await zappi.start_boost(amount):
            sys.exit("Could not start boost, charge mode must be Eco or Eco+")
        print(f"Start boosting with {amount}kWh")
    elif args.action == "smart-boost":
        missing = "The boost amount (kWh) and the time to complete by must be specified"
        if len(args.arg) < 2:
            sys.exit(missing)
        amount = number(args, "The boost amount must be specified, in whole kWh")
        complete_by = args.arg[1]
        if not await zappi.start_smart_boost(amount, complete_by):
            sys.exit("Could not start smart boost, charge mode must be Eco or Eco+")
        print(f"Start smart boosting with {amount}kWh complete by {complete_by}")
    elif args.action == "unlock":
        await zappi.unlock()
        print("Charger was unlocked")
    elif args.action == "cancel-delay":
        await zappi.cancel_smartregs_charge_delay()
        print("Cancelled smart regs delay")


async def eddi_action(eddi: Eddi, args: Namespace) -> None:
    """The actions that only an Eddi has"""
    if args.action == "mode":
        mode = one_of(EDDI_MODES, args, "A mode")
        await eddi.set_operating_mode(mode)
        print(f"Operating mode was set to {mode.capitalize()}")
    elif args.action == "boost":
        target = one_of(BOOST_TARGETS, args, "A boost target and time")
        minutes = number(args, "The boost time must be specified, in whole minutes", 1)
        if not await eddi.manual_boost(target, minutes):
            sys.exit("Could not start boost")
        print(f"Start boosting {target} for {minutes} minutes")
    elif args.action == "heaterpriority":
        target = one_of(BOOST_TARGETS, args, "A priority target")
        if not await eddi.set_heater_priority(target):
            sys.exit("Could not set heater priority")
        print(f"Heater priority was set to {target}")


async def libbi_action(libbi: Libbi, args: Namespace) -> None:
    """The actions that only a Libbi has"""
    if args.action == "mode":
        mode = one_of(LIBBI_MODES, args, "A mode")
        await libbi.set_operating_mode(mode)
        print(f"Operating mode was set to {mode.capitalize()}")
    elif args.action == "chargefromgrid":
        allowed = one_of(["true", "false"], args, "Charge from grid")
        if not await libbi.set_charge_from_grid(allowed == "true"):
            sys.exit("Could not set charge from grid, an app login is needed")
        print(f"Charge from grid was set to {allowed.capitalize()}")
    elif args.action == "chargetarget":
        target = number(args, "The charge target must be specified in Wh")
        if not await libbi.set_charge_target(target):
            sys.exit("Could not set charge target, an app login is needed")
        print(f"Charge target was set to {target}Wh")


def ask_app_login(args: Namespace) -> tuple[str, str]:
    """The app email and password, asked for when they are not given"""
    if args.skip_oauth:
        return "", ""
    email = args.app_email or input(
        "App email (enter to skip; only needed for libbi, tariff and zappi export margin): "
    )
    if not email:
        return "", ""
    return email, args.app_password or getpass(prompt="App password: ")


async def prepare_app_login(conn: Connection) -> None:
    """Sign in to the app and find the location, which a guest account needs.

    Most commands only need the hub, so they go on while the app cannot be reached.
    """
    try:
        await conn.find_location()
    except WrongAppCredentials:
        raise
    except MyenergiException as err:
        print(f"The myenergi app is not available: {err}", file=sys.stderr)


async def find_devices(
    client: MyenergiClient, conn: Connection, args: Namespace
) -> list[BaseDevice]:
    """The devices that `myenergi <kind> [-s serial]` is about, with their data"""
    if args.serial is None:
        devices = await client.get_devices(args.command)
        if not devices:
            sys.exit(f"No {args.command} found")
        return devices
    device = device_factory(conn, args.command, args.serial)
    await device.refresh()
    if args.action == "show" and not args.json:
        await device.refresh_extra()
    return [device]


async def run_command(
    client: MyenergiClient, conn: Connection, args: Namespace, has_app_login: bool
) -> None:
    """Run the command that was asked for"""
    if args.command == "list":
        for device in await client.get_devices(args.kind):
            if args.json:
                print_json(device.data)
            else:
                print(device.show(True))
    elif args.command == "overview":
        print(await client.show())
    elif args.command == "tariff":
        await tariff_command(client.hub, args)
    else:
        for device in await find_devices(client, conn, args):
            await device_action(device, args, has_app_login)


async def main(args: Namespace) -> None:
    """Log in and run one command. Exits with a message when it fails."""
    # Before asking for a login, which the version does not need
    if args.version:
        print(Path(__file__).with_name("VERSION").read_text().strip())
        sys.exit(0)
    if args.command not in [*DEVICE_TYPES, "list", "overview", "tariff"]:
        sys.exit("Dont know what to do, type myenergi --help for available commands")
    username = args.username or input("Please enter your hub serial number: ")
    password = args.password or getpass(prompt="Password (apikey): ")
    app_email, app_password = ask_app_login(args)
    has_app_login = bool(app_email and app_password)
    try:
        if args.debug:
            # Other libraries log whole addresses, which hold serial numbers
            logging.getLogger("pymyenergi").setLevel(logging.DEBUG)
        conn = Connection(
            username, password, app_password, app_email, lazy_app_login=True
        )
        if has_app_login:
            await prepare_app_login(conn)
        await run_command(MyenergiClient(conn), conn, args, has_app_login)
    except WrongAppCredentials as err:
        sys.exit(f"Wrong app email or password ({err})")
    except WrongCredentials:
        sys.exit("Wrong username or password")
    except (MyenergiException, ValueError) as err:
        # A refused command or a wrong argument: one line, no traceback
        sys.exit(str(err))


def cli() -> None:
    """Read the config file and the arguments, and run the command"""
    # Without interpolation, which gives a % in a password a meaning
    config = configparser.ConfigParser(interpolation=None)
    config["hub"] = {"serial": "", "password": "", "app_password": "", "app_email": ""}
    config.read([".myenergi.cfg", os.path.expanduser("~/.myenergi.cfg")])
    parser = argparse.ArgumentParser(prog="myenergi", description="myenergi CLI.")
    parser.add_argument(
        "-u",
        "--username",
        dest="username",
        default=config.get("hub", "serial"),
    )
    parser.add_argument(
        "-p",
        "--password",
        dest="password",
        default=config.get("hub", "password").strip('"'),
    )
    parser.add_argument(
        "-a",
        "--app_password",
        dest="app_password",
        default=config.get("hub", "app_password").strip('"'),
    )
    parser.add_argument(
        "-e",
        "--app_email",
        dest="app_email",
        default=config.get("hub", "app_email").strip('"'),
    )
    parser.add_argument(
        "--skip-oauth", dest="skip_oauth", action="store_true", default=False
    )
    parser.add_argument("-d", "--debug", dest="debug", action="store_true")
    parser.add_argument("-j", "--json", dest="json", action="store_true", default=False)
    parser.add_argument("--version", dest="version", action="store_true", default=False)
    subparsers = parser.add_subparsers(dest="command", help="sub-command help")
    subparser_list = subparsers.add_parser("list", help="list devices")
    subparser_list.add_argument("-k", "--kind", dest="kind", default="all")
    subparsers.add_parser("overview", help="show overview")
    for kind, actions in DEVICE_ACTIONS.items():
        subparser = subparsers.add_parser(
            kind, help=f"use {kind} --help for available commands"
        )
        subparser.add_argument("-s", "--serial", dest="serial", default=None)
        subparser.add_argument("action", choices=actions)
        subparser.add_argument("arg", nargs="*")

    subparser_tariff = subparsers.add_parser(
        "tariff", help="use tariff --help for available commands"
    )
    subparser_tariff.add_argument("action", choices=["show"])

    args = parser.parse_args()

    asyncio.run(main(args))
