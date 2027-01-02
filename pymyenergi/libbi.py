from typing import Any

from pymyenergi.connection import Connection
from pymyenergi.exceptions import MyenergiException
from pymyenergi.exceptions import unexpected_response

from . import LIBBI
from .base_device import MeteredDevice
from .base_device import not_negative
from .base_device import scaled
from .base_device import unknown_choice
from .export_margin import AppRead
from .export_margin import ExportMarginMixin

STATES = {
    0: "Off",
    1: "On",
    2: "Battery Full",
    4: "Idle",
    5: "Charging",
    6: "Discharging",
    7: "Duration Charging",
    8: "Duration Drain",
    11: "Stopped",
    12: "Target Charge",
    51: "Boosting",
    53: "Boosting",
    55: "Boosting",
    104: "Full",
    253: "BMS Upgrading",
    # fault codes from user operating instructions
    58: "Generation CT Polarity",
    101: "Battery Empty",
    102: "Battery Full",
    106: "Grid CT Lost",
    107: "Local Comms Lost",
    151: "Inverter Undervoltage",
    152: "Inverter Overvoltage",
    153: "Inverter Under Frequency",
    154: "Inverter Over Frequency",
    156: "Battery Lost",
    157: "Battery Undervoltage",
    158: "Battery Voltage Low",
    159: "Battery Voltage High",
    160: "Overload",
    161: "GFCI Over Threshold",
    163: "Fan Fault",
    164: "Bat Under Capacity",
    165: "BMS Discharge Over Current",
    166: "BMS Charge Over Current",
    167: "BMS Over Voltage",
    168: "BMS Over Temperature",
    169: "BMS Discharge Temperature Low",
    170: "Battery Voltage Imbalance",
    171: "BMS Communications Fault",
    172: "BMS Under Voltage",
    173: "BMS Charge Temperature Low",
    174: "BMS Voltage High",
    175: "BMS Temperature High",
    176: "Grid CT Polarity",
    183: "Inv Comms Lost",
    184: "Controller Undervoltage",
    185: "Controller Overvoltage",
    186: "Controller Under Frequency",
    187: "Controller Over Frequency",
    190: "BMS Calibrating",
    201: "Soft Timeout",
    202: "Internal Voltage Short",
    203: "GFCI Sensor Fault",
    205: "Bus Low Fault",
    206: "Bus High Fault",
    207: "Bus Short Fault",
    208: "PV ISO Under",
    209: "PV Input Short Circuit",
    210: "Bypass Relay Fault",
    211: "Inverter Overcurrent",
    212: "Inverter DC Over",
    213: "Ambient Over Temperature",
    214: "Sink Over Temperature",
    215: "Grid Relay Fault",
    216: "Discharge Overcurrent",
    217: "Charge Overcurrent",
    219: "Inverter Abnormal",
    220: "EPS Relay Fault",
    232: "SCI Fault",
    233: "SoC Recovery",
    234: "Calibration Charge",
    251: "Upgrading DSP",
    252: "Upgrading ARM",
}

# The app has more modes (capture, charge, match), but those cannot be set
LIBBI_MODES = ["Stopped", "Normal", "Export"]
LIBBI_MODE_CONFIG = {
    "Stopped": {"mode_int": 0, "mode_name": "STOP"},
    "Normal": {"mode_int": 1, "mode_name": "BALANCE"},
    "Export": {"mode_int": 5, "mode_name": "DRAIN"},
}


class Libbi(ExportMarginMixin, MeteredDevice):
    """A Libbi, a home battery."""

    def __init__(
        self,
        connection: Connection,
        serialno: int | str,
        data: dict[str, Any] | None = None,
    ) -> None:
        self._app_settings_read = AppRead("libbi app settings")
        super().__init__(connection, serialno, data)

    async def refresh_extra(self) -> None:
        """Read the settings that only the app has, if there is an app login"""
        if not self._connection.has_app_login:
            return
        # After a failure the app is not asked for the export margin either: it
        # would most likely fail too, and the hub data waits for this
        if await self._app_settings_read.run(self._refresh_app_settings):
            await self._refresh_export_margin()

    async def _refresh_app_settings(self) -> None:
        """Read charge from grid and the charge target from the app API."""
        serial = str(self._serialno)
        url = "/api/AccountAccess/LibbiMode?serialNo=" + serial
        changes = self._changes["charge_from_grid"]
        reply = await self._connection.get(url, oauth=True)
        try:
            enabled = reply["content"][serial]
        except (KeyError, TypeError) as err:
            raise unexpected_response(url, reply) from err
        # The text "false" would read as enabled
        if not isinstance(enabled, bool):
            raise unexpected_response(url, reply)
        self._keep_reading("charge_from_grid", enabled, changes)

        url = "/api/AccountAccess/" + serial + "/LibbiChargeSetup"
        changes = self._changes["charge_target"]
        reply = await self._connection.get(url, oauth=True)
        try:
            target = reply["content"]["energyTarget"]
        except (KeyError, TypeError) as err:
            raise unexpected_response(url, reply) from err
        # charge_target divides it, so anything but a number would fail later
        # (a bool counts as an int in Python, so it is excluded by name)
        if target is not None and (
            isinstance(target, bool) or not isinstance(target, (int, float))
        ):
            raise unexpected_response(url, reply)
        self._keep_reading("charge_target", target, changes)

    @property
    def kind(self) -> str:
        return LIBBI

    @property
    def status(self) -> str | None:
        """Current status, one of STATES, None for an unknown code"""
        return self._name_of("sta", STATES)

    @property
    def local_mode(self) -> str | None:
        """Operating mode as the API names it, see get_mode_description"""
        return self._str("lmo")

    @property
    def consumed_session(self) -> float | None:
        """Energy diverted this session kWh"""
        return self._float("che")

    @property
    def state_of_charge(self) -> int | None:
        """State of Charge in %"""
        return self._int("soc")

    @property
    def battery_size(self) -> float | None:
        """Battery size in kWh"""
        return scaled(self._float("mbc"), 1000)

    @property
    def inverter_size(self) -> float | None:
        """Inverter size in kW"""
        return scaled(self._float("mic"), 1000)

    @property
    def grid_import(self) -> float | None:
        """Grid import from history data"""
        return self.history_data.get("grid_import")

    @property
    def grid_export(self) -> float | None:
        """Grid export from history data"""
        return self.history_data.get("grid_export")

    @property
    def battery_charge(self) -> float | None:
        """Battery charge from history data"""
        return self.history_data.get("battery_charge")

    @property
    def battery_discharge(self) -> float | None:
        """Battery discharge from history data"""
        return self.history_data.get("battery_discharge")

    @property
    def generated(self) -> float | None:
        """Solar generation from history data"""
        return self.history_data.get("generated")

    @property
    def charge_from_grid(self) -> bool | None:
        """Is charging from the grid enabled, None until it has been read"""
        if not self._connection.has_app_login:
            return None
        return self._extra_data.get("charge_from_grid")

    @property
    def charge_target(self) -> float | None:
        """Libbi charge target in kWh, None until it has been read"""
        if not self._connection.has_app_login:
            return None
        return scaled(self._extra_data.get("charge_target"), 1000)

    @property
    def prefix(self) -> str:
        return "L"

    def get_mode_description(self, mode: str | None) -> str:
        """Get the mode name as returned by myenergi API. E.g. Normal mode is BALANCE"""
        for name, config in LIBBI_MODE_CONFIG.items():
            if config["mode_name"] == mode:
                return name
        # Only warn about what the Libbi sent, not about the caller's own text
        if mode not in (None, "") and mode == self._data.get("lmo"):
            self._warn_unknown_value("lmo", mode)
        return "???"

    async def set_operating_mode(self, mode: str) -> bool:
        """Set operating mode"""
        config = LIBBI_MODE_CONFIG.get(mode.capitalize())
        if config is None:
            raise unknown_choice("Mode", LIBBI_MODES, mode)
        await self._send_command(
            f"/cgi-libbi-mode-{self.prefix}{self._serialno}-{config['mode_int']}"
        )
        self._data["lmo"] = config["mode_name"]
        return True

    async def _app_write(self, url: str) -> None:
        """Send a change to the app API; raise if it refuses."""
        reply = await self._connection.put(url, oauth=True)
        # A refusal is HTTP 200 with status false
        if isinstance(reply, dict) and reply.get("status") is False:
            raise MyenergiException("APP_COMMAND_REFUSED")

    async def set_charge_from_grid(self, charge_from_grid: bool) -> bool:
        """Set charge from grid. Returns False without an app login."""
        if not self._connection.has_app_login:
            return False
        await self._app_write(
            f"/api/AccountAccess/LibbiMode?chargeFromGrid={charge_from_grid}&serialNo={self._serialno}"
        )
        self._keep_change("charge_from_grid", charge_from_grid)
        return True

    async def set_charge_target(self, charge_target: int) -> bool:
        """Set charge target in Wh. Returns False without an app login."""
        charge_target = not_negative(charge_target, "Charge target")
        if not self._connection.has_app_login:
            return False
        await self._app_write(
            f"/api/AccountAccess/{self._serialno}/TargetEnergy?targetEnergy={charge_target}"
        )
        self._keep_change("charge_target", charge_target)
        return True

    def show(self, short_format: bool = False) -> str:
        """Returns a string with all data in human readable format"""
        ret = ""
        name = ""
        if self.name:
            name = f" {self.name}"
        ret = ret + f"Libbi S/N {self.serial_number}"
        ret = ret + f"{name}"
        if short_format:
            return ret
        ret = ret.center(80, "-") + "\n"
        ret = ret + f"Libbi priority: {self.priority}\n"
        ret = ret + f"Battery size: {self.battery_size}kWh\n"
        ret = ret + f"Inverter size: {self.inverter_size}kW\n"
        ret = ret + f"State of Charge: {self.state_of_charge}%\n"
        ret = ret + f"Generating: {self.power_generated}W\n"
        ret = ret + f"Grid: {self.power_grid}W\n"
        ret = ret + f"Status: {self.status}\n"
        ret = ret + "Local Mode: " + self.get_mode_description(self.local_mode) + "\n"
        ret = ret + "Charge from Grid: "
        if self.charge_from_grid is None:
            ret = ret + "<unavailable>\n"
        elif self.charge_from_grid:
            ret = ret + "Enabled\n"
        else:
            ret = ret + "Disabled\n"
        ret = ret + "Charge target: "
        if self.charge_target is None:
            ret = ret + "<unavailable>\n"
        else:
            ret = ret + f"{self.charge_target}kWh\n"
        ret = ret + self._show_export_margin() + "\n"
        for number, ct in enumerate(self.clamps, start=1):
            ret = ret + f"CT {number} {ct.name} {ct.power}W phase {ct.phase}\n"
        ret = ret + self._show_energy()

        if not self._connection.has_app_login:
            ret = (
                ret
                + "No app credentials provided - the above information might not be totally accurate\n"
            )
        return ret
