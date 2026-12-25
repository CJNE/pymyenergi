import argparse
import asyncio
import configparser
import json
import logging
import os
import sys
from getpass import getpass

from pymyenergi.client import MyenergiClient
from pymyenergi.client import device_factory
from pymyenergi.connection import Connection
from pymyenergi.eddi import BOOST_TARGETS
from pymyenergi.eddi import EDDI_MODES
from pymyenergi.exceptions import MyenergiException
from pymyenergi.exceptions import UnsupportedCommand
from pymyenergi.exceptions import WrongCredentials
from pymyenergi.libbi import LIBBI_MODES
from pymyenergi.zappi import CHARGE_MODES

from . import EDDI
from . import HARVI
from . import LIBBI
from . import ZAPPI

logging.basicConfig()
logging.root.setLevel(logging.WARNING)


async def tariff_command(hub, args):
    """`myenergi tariff show` and `myenergi tariff set <json>`"""
    if args.action == "set" and not args.arg:
        sys.exit("The new tariff must be specified, as JSON")
    await hub.refresh_tariff()
    if args.action == "set":
        if not await hub.set_tariff(args.arg[0]):
            sys.exit("Failed to update tariff")
        print("Tariff was updated")
        return
    if hub.energy_provider is None:
        sys.exit("No tariff found (an app login is needed)")
    if not args.json:
        print(hub.show_tariff())
        return
    tariff = await hub.get_tariff()
    if tariff is None:
        sys.exit("No tariff is set up")
    print(json.dumps(tariff, indent=2))


async def main(args):
    # handle --version first; no need to authenticate for this
    if args.version:
        ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
        version_file = open(os.path.join(ROOT_DIR, "VERSION"))
        version = version_file.read().strip()
        print(version)
        sys.exit(0)
    # no need to ask for a login if we don't know what to do
    if args.command not in [ZAPPI, EDDI, HARVI, LIBBI, "list", "overview", "tariff"]:
        sys.exit("Dont know what to do, type myenergi --help form available commands")
    username = args.username or input("Please enter your hub serial number: ")
    password = args.password or getpass(prompt="Password (apikey): ")
    if not args.skip_oauth:
        app_email = args.app_email or input(
            "App email (enter to skip; only needed for libbi, tariff and zappi export margin): "
        )
        if app_email:
            app_password = args.app_password or getpass(prompt="App password: ")
        else:
            app_password = ""
    else:
        app_email = ""
        app_password = ""
    conn = Connection(username, password, app_password, app_email)
    if app_email and app_password:
        await conn.discoverLocations()
        await conn.discoverHubs()
    if args.debug:
        logging.root.setLevel(logging.DEBUG)
    client = MyenergiClient(conn)
    try:
        if args.command == "list":
            devices = await client.get_devices(args.kind)
            for device in devices:
                if args.json:
                    print(json.dumps(device.data, indent=2))
                else:
                    print(device.show(True))
        elif args.command == "overview":
            out = await client.show()
            print(out)
        elif args.command == "tariff":
            await tariff_command(client.hub, args)
        else:
            if args.serial is None:
                devices = await client.get_devices(args.command)
            else:
                devices = [device_factory(conn, args.command, args.serial)]
                await devices[0].refresh()
                if (
                    args.command in [ZAPPI, LIBBI]
                    and args.action == "show"
                    and not args.json
                ):
                    await devices[0].refresh_extra()
            for device in devices:
                if args.action == "show":
                    if args.json:
                        print(json.dumps(device.data, indent=2))
                    else:
                        print(device.show())
                elif args.action == "energy":
                    data = await device.energy_today(args.json)
                    if args.json:
                        print(json.dumps(data, indent=2))
                    else:
                        for key in data.keys():
                            print(f"{key}: {data[key]}kWh")
                elif args.action == "stop" and args.command == ZAPPI:
                    await device.stop_charge()
                    print("Charging was stopped")
                elif args.action == "mode" and args.command == ZAPPI:
                    if (
                        len(args.arg) < 1
                        or args.arg[0].capitalize() not in CHARGE_MODES[1:]
                    ):
                        modes = ", ".join(CHARGE_MODES[1:])
                        sys.exit(f"A mode must be specified, one of {modes}")
                    await device.set_charge_mode(args.arg[0])
                    print(f"Charging was set to {args.arg[0].capitalize()}")
                elif args.action == "mode" and args.command == EDDI:
                    if len(args.arg) < 1 or args.arg[0].capitalize() not in EDDI_MODES:
                        modes = ", ".join(EDDI_MODES)
                        sys.exit(f"A mode must be specified, one of {modes}")
                    await device.set_operating_mode(args.arg[0])
                    print(f"Operating mode was set to {args.arg[0].capitalize()}")
                elif args.action == "mode" and args.command == LIBBI:
                    if len(args.arg) < 1 or args.arg[0].capitalize() not in LIBBI_MODES:
                        modes = ", ".join(LIBBI_MODES)
                        sys.exit(f"A mode must be specified, one of {modes}")
                    await device.set_operating_mode(args.arg[0])
                    print(f"Operating mode was set to {args.arg[0].capitalize()}")
                elif args.action == "chargefromgrid" and args.command == LIBBI:
                    if len(args.arg) < 1 or args.arg[0].capitalize() not in [
                        "True",
                        "False",
                    ]:
                        sys.exit("A mode must be specified, one of true or false")
                    if not await device.set_charge_from_grid(
                        args.arg[0].lower() == "true"
                    ):
                        sys.exit(
                            "Could not set charge from grid, an app login is needed"
                        )
                    print(f"Charge from grid was set to {args.arg[0].capitalize()}")
                elif args.action == "chargetarget" and args.command == LIBBI:
                    if len(args.arg) < 1 or not args.arg[0].isnumeric():
                        sys.exit("The charge target must be specified in Wh")
                    if not await device.set_charge_target(int(args.arg[0])):
                        sys.exit("Could not set charge target, an app login is needed")
                    print(f"Charge target was set to {args.arg[0]}Wh")
                elif args.action == "mingreen" and args.command == ZAPPI:
                    if len(args.arg) < 1:
                        sys.exit("A minimum green level must be provided")
                    await device.set_minimum_green_level(args.arg[0])
                    print(f"Minimum green level was set to {args.arg[0]}")
                elif args.action == "exportmargin" and args.command in [ZAPPI, LIBBI]:
                    if len(args.arg) < 1 or not args.arg[0].isnumeric():
                        sys.exit("The export margin must be specified in W")
                    ok = await device.set_export_margin(args.arg[0])
                    if not ok:
                        if not (app_email and app_password):
                            sys.exit(
                                "App credentials are required to set the export margin"
                            )
                        sys.exit("Could not set the export margin, the app refused it")
                    print(f"Export margin was set to {args.arg[0]}W")
                elif args.action == "boost" and args.command == ZAPPI:
                    if len(args.arg) < 1:
                        sys.exit("The boost amount must be specified, in kWh")
                    if not await device.start_boost(args.arg[0]):
                        sys.exit(
                            "Could not start boost, charge mode must be Eco or Eco+"
                        )
                    print(f"Start boosting with {args.arg[0]}kWh")
                elif args.action == "unlock" and args.command == ZAPPI:
                    await device.unlock()
                    print("Charger was unlocked")
                elif args.action == "cancel-delay" and args.command == ZAPPI:
                    await device.cancel_smartregs_charge_delay()
                    print("Cancelled smart regs delay")
                elif args.action == "boost" and args.command == EDDI:
                    if len(args.arg) < 2 or args.arg[0] not in BOOST_TARGETS:
                        targets = ", ".join(BOOST_TARGETS)
                        sys.exit(
                            f"A boost target and time must be specified, one of {targets}"
                        )
                    if not await device.manual_boost(args.arg[0], args.arg[1]):
                        sys.exit("Could not start boost")
                    print(f"Start boosting {args.arg[0]} for {args.arg[1]} minutes")
                elif args.action == "priority" and args.command in [EDDI, ZAPPI, LIBBI]:
                    if len(args.arg) < 1:
                        sys.exit("A priority must be specified, a number")
                    if not await device.set_priority(args.arg[0]):
                        sys.exit("Could not set device priority")
                    print(f"Device priority was set to {args.arg[0]}")
                elif args.action == "heaterpriority" and args.command == EDDI:
                    if len(args.arg) < 1 or args.arg[0] not in BOOST_TARGETS:
                        targets = ", ".join(BOOST_TARGETS)
                        sys.exit(
                            f"A priority target must be specified, one of {targets}"
                        )
                    if not await device.set_heater_priority(args.arg[0]):
                        sys.exit("Could not set heater priority")
                    print(f"Heater priority was set to {args.arg[0]}")
                elif args.action == "smart-boost" and args.command == ZAPPI:
                    if len(args.arg) < 2:
                        sys.exit(
                            "The boost amount (kWh) and the time to complete by must be specified"
                        )
                    if not await device.start_smart_boost(args.arg[0], args.arg[1]):
                        sys.exit(
                            "Could not start smart boost, charge mode must be Eco or Eco+"
                        )
                    print(
                        f"Start smart boosting with {args.arg[0]}kWh complete by {args.arg[1]}"
                    )
    except WrongCredentials:
        sys.exit("Wrong username or password")
    except UnsupportedCommand as err:
        sys.exit(err.message)
    except (MyenergiException, ValueError) as err:
        # A refused command or a wrong argument: one line, no traceback
        sys.exit(str(err))


def cli():
    config = configparser.ConfigParser()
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
    subparser_zappi = subparsers.add_parser(
        ZAPPI, help="use zappi --help for available commands"
    )
    subparser_zappi.add_argument("-s", "--serial", dest="serial", default=None)
    subparser_zappi.add_argument(
        "action",
        choices=[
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
    )
    subparser_zappi.add_argument("arg", nargs="*")
    subparser_eddi = subparsers.add_parser(
        EDDI, help="use eddi --help for available commands"
    )
    subparser_eddi.add_argument("-s", "--serial", dest="serial", default=None)
    subparser_eddi.add_argument(
        "action",
        choices=["show", "energy", "mode", "boost", "heaterpriority", "priority"],
    )
    subparser_eddi.add_argument("arg", nargs="*")

    subparser_harvi = subparsers.add_parser(
        HARVI, help="use harvi --help for available commands"
    )
    subparser_harvi.add_argument("-s", "--serial", dest="serial", default=None)
    subparser_harvi.add_argument("action", choices=["show"])
    subparser_harvi.add_argument("arg", nargs="*")

    subparser_libbi = subparsers.add_parser(
        LIBBI, help="use libbi --help for available commands"
    )
    subparser_libbi.add_argument("-s", "--serial", dest="serial", default=None)
    subparser_libbi.add_argument(
        "action",
        choices=[
            "show",
            "mode",
            "priority",
            "energy",
            "chargefromgrid",
            "chargetarget",
            "exportmargin",
        ],
    )
    subparser_libbi.add_argument("arg", nargs="*")

    subparser_tariff = subparsers.add_parser(
        "tariff", help="use tariff --help for available commands"
    )
    subparser_tariff.add_argument("action", choices=["show", "set"])
    subparser_tariff.add_argument("arg", nargs="*")

    args = parser.parse_args()

    asyncio.run(main(args))
