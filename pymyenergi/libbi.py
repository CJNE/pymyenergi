import logging
from time import monotonic

from pymyenergi.connection import Connection
from pymyenergi.exceptions import MyenergiException
from pymyenergi.exceptions import unexpected_response

from . import LIBBI
from .base_device import BaseDevice
from .base_device import scaled
from .export_margin import ExportMarginMixin
from .export_margin import app_read_due

_LOGGER = logging.getLogger(__name__)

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

LIBBI_MODES = ["Stopped", "Normal", "Export"]
LIBBI_MODE_CONFIG = {
    "Stopped": {"mode_int": 0, "mode_name": "STOP"},
    "Normal": {"mode_int": 1, "mode_name": "BALANCE"},
    "Export": {"mode_int": 5, "mode_name": "DRAIN"},
}
"""The myenergi app defines other modes as well (capture, charge, match), but these cannot be set"""


class Libbi(ExportMarginMixin, BaseDevice):
    """Libbi Client for myenergi API."""

    _app_settings_read_at = None
    _app_settings_failed = False

    def __init__(self, connection: Connection, serialno, data=None) -> None:
        self.history_data = {}
        self._extra_data = {}
        super().__init__(connection, serialno, data)

    async def refresh_extra(self):
        # only refresh this data if we have app credentials
        if self._connection.app_email and self._connection.app_password:
            # Every poll calls this; the app is asked every 5 minutes at most
            if app_read_due(self._app_settings_read_at):
                self._app_settings_read_at = monotonic()
                # A failing app login must not stop the hub data from being read
                try:
                    await self._refresh_app_settings()
                except MyenergiException as e:
                    level = (
                        logging.DEBUG if self._app_settings_failed else logging.WARNING
                    )
                    _LOGGER.log(level, f"Could not fetch the libbi app settings: {e}")
                    self._app_settings_failed = True
                    return
                self._app_settings_failed = False

            await self._refresh_export_margin()

    async def _refresh_app_settings(self):
        """Read charge from grid and the charge target from the app API."""
        # check if charge from grid is enabled
        serial = str(self.serial_number)
        url = "/api/AccountAccess/LibbiMode?serialNo=" + serial
        reply = await self._connection.get(url, oauth=True)
        try:
            enabled = reply["content"][serial]
        except (KeyError, TypeError) as err:
            raise unexpected_response(url, reply) from err
        # The text "false" would read as enabled
        if not isinstance(enabled, bool):
            raise unexpected_response(url, reply)
        self._extra_data["charge_from_grid"] = enabled

        # check the target for grid charging
        url = "/api/AccountAccess/" + serial + "/LibbiChargeSetup"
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
        self._extra_data["charge_target"] = target

    @property
    def kind(self):
        return LIBBI

    @property
    def status(self):
        """Get current known status"""
        # Unknown code: None, like the Zappi and Eddi
        return self._name_of("sta", STATES, 1)

    @property
    def local_mode(self):
        """Get current known status"""
        return self._data.get("lmo", 1)

    @property
    def ct_keys(self):
        """Return CT key names that are not none"""
        keys = {}
        for i in range(6):
            ct = getattr(self, f"ct{i + 1}")
            if ct.name_as_key == "ct_none":
                continue
            keys[ct.name_as_key] = keys.get(ct.name_as_key, 0) + 1
        return keys

    @property
    def ct3(self):
        """Current transformer 3"""
        return self._create_ct(3)

    @property
    def ct4(self):
        """Current transformer 4"""
        return self._create_ct(4)

    @property
    def ct5(self):
        """Current transformer 4"""
        return self._create_ct(5)

    @property
    def ct6(self):
        """Current transformer 4"""
        return self._create_ct(6)

    @property
    def supply_frequency(self):
        """Supply frequency in Hz"""
        return self._data.get("frq")

    @property
    def supply_voltage(self):
        """Supply voltage in V"""
        return scaled(self._data.get("vol"), 10)

    @property
    def consumed_session(self):
        """Energy diverted this session kWh"""
        return self._data.get("che")

    @property
    def power_grid(self):
        """Grid power in W"""
        return self._data.get("grd")

    @property
    def power_generated(self):
        """Generated power in W"""
        return self._data.get("gen")

    @property
    def energy_total(self):
        """Device total energy from history data"""
        return self.history_data.get("device_total")

    @property
    def energy_green(self):
        """Device green energy from history data"""
        return self.history_data.get("device_green")

    @property
    def state_of_charge(self):
        """State of Charge in %"""
        return self._data.get("soc")

    @property
    def priority(self):
        """Current priority"""
        return self._data.get("pri")

    @property
    def battery_size(self):
        """Battery size in kwh"""
        return scaled(self._data.get("mbc"), 1000)

    @property
    def inverter_size(self):
        """Inverter size in kwh"""
        return scaled(self._data.get("mic"), 1000)

    @property
    def grid_import(self):
        """Grid import from history data"""
        return self.history_data.get("grid_import")

    @property
    def grid_export(self):
        """Grid export from history data"""
        return self.history_data.get("grid_export")

    @property
    def battery_charge(self):
        """Battery charge from history data"""
        return self.history_data.get("battery_charge")

    @property
    def battery_discharge(self):
        """Battery discharge from history data"""
        return self.history_data.get("battery_discharge")

    @property
    def generated(self):
        """Solar generation from history data"""
        return self.history_data.get("generated")

    @property
    def charge_from_grid(self):
        """Is charging from the grid enabled?"""
        if self._connection.app_email and self._connection.app_password:
            return self._extra_data.get("charge_from_grid")
        else:
            return None

    @property
    def charge_target(self):
        """Libbi charge target in kWh, None until it has been read"""
        if not (self._connection.app_email and self._connection.app_password):
            return None
        target = self._extra_data.get("charge_target")
        if target is None:
            return None
        return target / 1000

    @property
    def prefix(self):
        return "L"

    def get_mode_description(self, mode: str):
        """Get the mode name as returned by myenergi API. E.g. Normal mode is BALANCE"""
        for k in LIBBI_MODE_CONFIG:
            if LIBBI_MODE_CONFIG[k]["mode_name"] == mode:
                return k
        # Only warn about what the Libbi sent, not about the caller's own text
        if mode not in (None, "") and mode == self._data.get("lmo"):
            self._warn_unknown_value("lmo", mode)
        return "???"

    async def set_operating_mode(self, mode: str):
        """Set operating mode"""
        mode_int = LIBBI_MODE_CONFIG[mode.capitalize()]["mode_int"]
        await self._send_command(
            f"/cgi-libbi-mode-{self.prefix}{self._serialno}-{mode_int}"
        )
        self._data["lmo"] = LIBBI_MODE_CONFIG[mode.capitalize()]["mode_name"]
        return True

    async def set_charge_from_grid(self, charge_from_grid: bool):
        """Set charge from grid"""
        if self._connection.app_email and self._connection.app_password:
            await self._connection.put(
                f"/api/AccountAccess/LibbiMode?chargeFromGrid={charge_from_grid}&serialNo={self._serialno}",
                oauth=True,
            )
            self._extra_data["charge_from_grid"] = charge_from_grid
            return True
        else:
            return False

    async def set_priority(self, priority):
        """Set device priority"""
        await self._send_command(
            f"/cgi-set-priority-{self.prefix}{self._serialno}-{int(priority)}"
        )
        self._data["pri"] = int(priority)
        return True

    async def set_charge_target(self, charge_target: float):
        """Set charge target"""
        charge_target = int(charge_target)
        if self._connection.app_email and self._connection.app_password:
            await self._connection.put(
                f"/api/AccountAccess/{self._serialno}/TargetEnergy?targetEnergy={charge_target}",
                oauth=True,
            )
            self._extra_data["charge_target"] = charge_target
            return True
        else:
            return False

    def show(self, short_format=False):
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
        ret = ret + f"Inverter size: {self.inverter_size}kWh\n"
        ret = ret + f"State of Charge: {self.state_of_charge}%\n"
        ret = ret + f"Generating: {self.power_generated}W\n"
        ret = ret + f"Grid: {self.power_grid}W\n"
        ret = ret + f"Status: {self.status}\n"
        ret = ret + "Local Mode: " + self.get_mode_description(self.local_mode) + "\n"
        ret = ret + "Charge from Grid: "
        if self.charge_from_grid is not None:
            if self.charge_from_grid:
                ret = ret + "Enabled\n"
            else:
                ret = ret + "Disabled\n"
        else:
            ret = ret + "<unavailable>\n"
        ret = ret + "Charge target: "
        if self.charge_target is not None:
            ret = ret + f"{self.charge_target}kWh\n"
        else:
            ret = ret + "<unavailable>\n"
        ret = ret + self._show_export_margin() + "\n"
        ret = ret + f"CT 1 {self.ct1.name} {self.ct1.power}W phase {self.ct1.phase}\n"
        ret = ret + f"CT 2 {self.ct2.name} {self.ct2.power}W phase {self.ct2.phase}\n"
        ret = ret + f"CT 3 {self.ct3.name} {self.ct3.power}W phase {self.ct3.phase}\n"
        ret = ret + f"CT 4 {self.ct4.name} {self.ct4.power}W phase {self.ct4.phase}\n"
        ret = ret + f"CT 5 {self.ct5.name} {self.ct5.power}W phase {self.ct5.phase}\n"
        ret = ret + f"CT 6 {self.ct6.name} {self.ct6.power}W phase {self.ct6.phase}\n"
        for key in self.ct_keys:
            ret = ret + f"Energy {key} {self.history_data.get(key)}Wh\n"

        if not self._connection.app_email or not self._connection.app_password:
            ret += "No app credentials provided - the above information might not be totally accurate\n"
        return ret
