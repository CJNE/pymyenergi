import logging

from pymyenergi.connection import Connection
from pymyenergi.exceptions import MyenergiException

from . import ZAPPI
from .base_device import BaseDevice
from .export_margin import ExportMarginMixin

_LOGGER = logging.getLogger(__name__)

CHARGE_MODES = ["None", "Fast", "Eco", "Eco+", "Stopped"]
STATES = ["Unkn0", "Paused", "Unkn2", "Charging", "Boosting", "Completed"]
PLUG_STATES = {
    "A": "EV Disconnected",
    "B1": "EV Connected",
    "B2": "Waiting for EV",
    "C1": "EV ready to charge",
    "C2": "Charging",
    "F": "Fault",
    "U": "",
}
PHASES_STATES = {
    "SINGLE_PHASE": "1",
    "THREE_PHASE": "3",
    "AUTO": "auto",
}
SMARTREGS_CHARGE_DELAY_STATES = {
    54: "Charge Start Delay",
    55: "Charge Finish Delay",
    56: "Smart Charge Delay",
}
# `zsh` codes, named after the status texts of the myenergi app (3.18.1)
ZSH_STATUS = {
    1: "EV disconnected",
    2: "EV disconnected",
    4: "Waiting for surplus",
    5: "Surplus available",
    7: "Waiting for temperature",
    8: "Waiting for EV",
    9: "EV is preventing charging",
    10: "EV is full",
    11: "Checking RCD",
    12: "Charging",
    13: "Importing",
    14: "Charge stopping",
    17: "Waiting for limit",
    18: "EV vent",
    19: "Restarting",
    21: "Wrong cable",
    22: "Charging error (pilot signal)",
    23: "Lock fault",
    24: "Charging error (output)",
    25: "PE fault",
    26: "Communications error",
    27: "Self test failed",
    28: "Contactor fault",
    29: "RCD tripped",
    30: "Overload",
    31: "Voltage fault",
    32: "Voltage error",
    33: "Wrong phase rotation",
    34: "Wrong hardware detected",
    50: "Charging blocked",
    51: "EV preconditioning",
    52: "Phase switching in progress",
    53: "Charging stopped",
    54: "Waiting for random delay",
    55: "Finishing",
    56: "Smart charge delay",
    57: "Master lost",
    58: "Grid CT lost",
    59: "Not operative",
    60: "Waiting for schedule",
    61: "Session stopped",
}
# `zsh` codes that mean something is wrong
ZSH_FAULTS = {*range(21, 35), 50, 57, 58}
# The app's text by `sta`, used for zsh 6 when a charge is allowed
ZSH_6_STATUS = {
    1: "Waiting for surplus",
    2: "Waiting for surplus",
    3: "Charging",
    4: "Boosting",
    5: "EV is full",
}
PHASES_STRINGS = {
    "1": "SINGLE_PHASE",
    "3": "THREE_PHASE",
    "auto": "AUTO",
}
PHASE_SETTING = {
    "1": 0,
    "3": 1,
    "auto": 2,
}


class Zappi(ExportMarginMixin, BaseDevice):
    """Zappi Client for myenergi API."""

    def __init__(self, connection: Connection, serialno, data=None) -> None:
        self.history_data = {}
        self.boost_data = {}
        self._extra_data = {}
        super().__init__(connection, serialno, data)

    async def refresh(self):
        """Refresh device data"""
        self.data = await self.fetch_data()
        self.boost_data = await self.fetch_boost_data()

    async def refresh_extra(self):
        """Fetch app-only settings, requires app credentials"""
        await self._refresh_export_margin()

    async def fetch_boost_data(self):
        """Fetch data from myenergi"""
        response = await self._connection.get(
            f"/cgi-boost-time-{self.prefix}{self._serialno}"
        )
        data = response
        return data

    @property
    def kind(self):
        return ZAPPI

    @property
    def prefix(self):
        return "Z"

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
    def charge_mode(self):
        """Charge mode, one of Fast, Eco, Eco+ and Stopped"""
        return self._name_of("zmo", CHARGE_MODES, 0)

    @property
    def charge_added(self):
        """Charge added this session in kWh"""
        return self._data.get("che")

    @property
    def is_dst(self):
        """Is DST in use"""
        return self._data.get("dst") == 1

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
        """Current transformer 5"""
        return self._create_ct(5)

    @property
    def ct6(self):
        """Current transformer 6"""
        return self._create_ct(6)

    @property
    def supply_frequency(self):
        """Supply frequency in Hz"""
        return self._data.get("frq")

    @property
    def supply_voltage(self):
        """Supply voltage in V"""
        return self._data.get("vol", 0) / 10

    @property
    def power_grid(self):
        """Grid power in W"""
        return self._data.get("grd", 0)

    @property
    def power_generated(self):
        """Generated power in W"""
        return self._data.get("gen", 0)

    @property
    def status(self):
        """Current status, one of Paused, Charging or Completed"""
        return self._name_of("sta", STATES, 1)

    @property
    def app_status(self):
        """Status as the myenergi app shows it, None for a code it does not name

        More detailed than `status`, for example "Phase switching in progress".
        """
        zsh = self._data.get("zsh")
        if zsh == 6:
            if self.locked and not self.charge_session_allowed:
                return "Locked"
            return self._name_of("sta", ZSH_6_STATUS) or "Waiting for EV"
        return self._name_of("zsh", ZSH_STATUS)

    @property
    def active_boost(self):
        """Running boost: Manual, Smart, Timer or "None"; None without boost flags"""
        flags = {"Manual": "bsm", "Smart": "bss", "Timer": "bst"}
        for boost, key in flags.items():
            if self._data.get(key) == 1:
                return boost
        values = [self._data[key] for key in flags.values() if key in self._data]
        return "None" if values and all(value == 0 for value in values) else None

    @property
    def fault(self):
        """Text of the current fault, None when there is no fault"""
        zsh = self._data.get("zsh")
        return ZSH_STATUS[zsh] if zsh in ZSH_FAULTS else None

    @property
    def plugged_in(self):
        """Is a vehicle plugged in, None when the Zappi does not say (fault)"""
        pst = self._data.get("pst")
        if pst == "A":
            return False
        return True if pst in ("B1", "B2", "C1", "C2") else None

    @property
    def is_charging(self):
        """Is the vehicle charging, in any charge mode or boost, None if unknown"""
        pst = self._data.get("pst")
        if pst == "C2":
            return True
        return False if pst in ("A", "B1", "B2", "C1", "F") else None

    @property
    def plug_status(self):
        """Plug status, one of EV Disconnected, EV Connected, Waiting for EV, EV Ready to charge, Charging or Fault"""
        return self._name_of("pst", PLUG_STATES, "U") or ""

    @property
    def priority(self):
        """Charger priority"""
        return self._data.get("pri", 0)

    @property
    def l1_phase(self):
        """What phase L1 is connected to"""
        return self._data.get("pha", 0)

    @property
    def locked(self):
        """Lock status"""
        return self._data.get("lck", 0) >> 0 & 1 == 1

    @property
    def lock_when_pluggedin(self):
        """Lock when plugged in status"""
        return self._data.get("lck", 0) >> 1 & 1 == 1

    @property
    def lock_when_unplugged(self):
        """Lock when unplugged status"""
        return self._data.get("lck", 0) >> 2 & 1 == 1

    @property
    def charge_when_locked(self):
        """Charge when locked enabled"""
        return self._data.get("lck", 0) >> 3 & 1 == 1

    @property
    def charge_session_allowed(self):
        """Allow charge override"""
        return self._data.get("lck", 0) >> 4 & 1 == 1

    @property
    def minimum_green_level(self):
        """Minimum green level"""
        return self._data.get("mgl", -1)

    @property
    def smart_boost_start_hour(self):
        """Smart boost starting at hour, None if the Zappi does not send it"""
        return self._data.get("sbh")

    @property
    def smart_boost_start_minute(self):
        """Smart boost starting at minute"""
        return self._data.get("sbm")

    @property
    def smart_boost_amount(self):
        """Smart boost amount of energy to add"""
        return self._data.get("sbk")

    @property
    def energy_boost(self):
        """Device boosted energy from history data"""
        return self.history_data.get("device_boosted", 0)

    @property
    def energy_green(self):
        """Device green energy from history data"""
        return self.history_data.get("device_green", 0)

    @property
    def energy_total(self):
        """Device total energy from history data"""
        return self.history_data.get("device_total", 0)

    # @property
    # def boost_start_hour(self):
    #     """Boost starting at hour ??"""
    #     return self._data.get("tbh", -1)

    # @property
    # def boost_start_minute(self):
    #     """Boost starting at minute ??"""
    #     return self._data.get("tbm", -1)

    @property
    def boost_amount(self):
        """Boost amount of energy to add"""
        return self._data.get("tbk")

    # The following properties are have unknown purpose, names will change once known
    @property
    def bst(self):
        return self._data.get("bst")

    @property
    def bsm(self):
        """Boost mode maybe, turns 1 when manual boosting"""
        return self._data.get("bsm")

    @property
    def bss(self):
        return self._data.get("bss")

    @property
    def tz(self):
        return self._data.get("tz")

    @property
    def pwm(self):
        return self._data.get("pwm", 0) / 100

    @property
    def zs(self):
        return self._data.get("zs")

    @property
    def rac(self):
        return self._data.get("rac")

    @property
    def rrac(self):
        return self._data.get("rrac")

    @property
    def zsh(self):
        return self._data.get("zsh")

    @property
    def zsl(self):
        return self._data.get("zsl")

    @property
    def num_phases(self):
        return self._name_of("phaseSetting", PHASES_STATES) or ""

    @property
    def update_available(self):
        return self._data.get("newBootloaderAvailable", False)

    @property
    def rdc(self):
        return self._data.get("rdc")

    @property
    def smartregs_charge_delay(self):
        """Smart regs charge delay"""
        return SMARTREGS_CHARGE_DELAY_STATES.get(self.zsh, "No Delay")

    @property
    def being_tampered_with(self):
        """Being tampered with (Is front cover removed)"""
        return self._data.get("beingTamperedWith", False)

    def show(self, short_format=False):
        """Returns a string with all data in human readable format"""
        name = ""
        ret = ""
        if self.name:
            name = f" {self.name}"
        ret = ret + f"Zappi S/N {self.serial_number}"
        ret = ret + f"{name} version {self.firmware_version}"
        if self.update_available:
            ret = ret + " (update available)"
        if short_format:
            return ret
        ret = ret.center(80, "-") + "\n"
        ret = ret + f"Status: {self.status}\n"
        ret = ret + f"Plug status: {self.plug_status}\n"
        ret = ret + f"Locked: {self.locked}\n"
        ret = ret + f"Charge added: {self.charge_added}\n"
        ret = ret + f"Priority: {self.priority}\n"
        ret = ret + f"Charge mode: {self.charge_mode} {self.num_phases} phase\n"
        ret = ret + f"PWM: {self.pwm}%\n"
        ret = ret + "\n"
        ret = ret + f"Lock when plugged in   : {self.lock_when_pluggedin}\n"
        ret = ret + f"Lock when unplugged    : {self.lock_when_unplugged}\n"
        ret = ret + f"Charge when locked     : {self.charge_when_locked}\n"
        ret = ret + f"Charge session allowed : {self.charge_session_allowed}\n"
        ret = ret + "\n"
        ret = ret + f"CT 1 {self.ct1.name} {self.ct1.power}W\n"
        ret = ret + f"CT 2 {self.ct2.name} {self.ct2.power}W\n"
        ret = ret + f"CT 3 {self.ct3.name} {self.ct3.power}W\n"
        if self.ct4.name != "None":
            ret = ret + f"CT 4 {self.ct4.name} {self.ct4.power}W\n"
        if self.ct5.name != "None":
            ret = ret + f"CT 5 {self.ct5.name} {self.ct5.power}W\n"
        if self.ct6.name != "None":
            ret = ret + f"CT 6 {self.ct6.name} {self.ct6.power}W\n"
        ret = ret + "\n"
        ret = ret + f"Supply voltage: {self.supply_voltage}V\n"
        ret = ret + f"Line frequency: {self.supply_frequency}Hz\n"
        ret = ret + f"L1 phase: {self.l1_phase}\n"
        ret = ret + "Power:\n"
        ret = ret + f"  Grid      : {self.power_grid}W\n"
        ret = ret + f"  Generated : {self.power_generated}W\n"
        ret = ret + "\n"
        for key in self.ct_keys:
            ret = ret + f"Energy {key} {self.history_data.get(key, 0)}Wh\n"
        ret = ret + "\n"
        if self.boost_amount is None:
            ret = ret + "Boost: not set\n"
        else:
            ret = ret + f"Boost with {self.boost_amount}kWh\n"
        # These values stay stored after a smart boost ends, they do not say
        # that a boost is running
        hour = self.smart_boost_start_hour
        minute = self.smart_boost_start_minute
        amount = self.smart_boost_amount
        if hour is None or minute is None or amount is None:
            ret = ret + "Smart boost setting: not set\n"
        else:
            ret = (
                ret + f"Smart boost setting: {hour:02d}:{minute:02d} add {amount}kWh\n"
            )
        ret = ret + f"Minimum green level: {self.minimum_green_level}%\n"
        ret = ret + f"Smartregs charge delay: {self.smartregs_charge_delay}\n"
        ret = ret + f"Being tampered with: {self.being_tampered_with}\n"
        ret = ret + self._show_export_margin()
        return ret

    async def _send_mode_command(self, values):
        """Send a mode or boost command; raise if the hub refuses it."""
        reply = await self._connection.get(
            f"/cgi-zappi-mode-Z{self._serialno}-{values}"
        )
        status = reply.get("status", 0) if isinstance(reply, dict) else 0
        _LOGGER.debug("Zappi mode command reply status: %s", status)
        # A refusal is HTTP 200 with a status other than 0
        if str(status) != "0":
            raise MyenergiException(f"COMMAND_REFUSED_{status}")

    async def stop_charge(self):
        """Stop charge"""
        await self._send_mode_command("4-0-0-0000")
        return True

    async def stop_boost(self):
        """Stop charge"""
        await self._send_mode_command("0-2-0-0000")
        return True

    async def set_charge_mode(self, mode):
        """Set charge mode, one of Fast, Eco, Eco+ or Stopped"""
        mode_int = CHARGE_MODES.index(mode.capitalize())
        await self._send_mode_command(f"{mode_int}-0-0-0000")
        # Set local data if successful
        self._data["zmo"] = mode_int
        return True

    async def set_minimum_green_level(self, level):
        """Set minimum green level 0-100"""
        await self._connection.get(f"/cgi-set-min-green-Z{self._serialno}-{level}")
        # Set local data if successful
        self._data["mgl"] = level
        return True

    async def set_phase_setting(self, phase):
        """Set phase setting, can be set 1/3/auto"""
        phasesetting_int = PHASE_SETTING.get(phase)
        if phasesetting_int is None:
            raise ValueError(
                f"Phase setting must be one of 1, 3 or auto, got {phase!r}"
            )
        await self._connection.get(
            f"/cgi-zappi-phase-setting-Z{self._serialno}-{phasesetting_int}"
        )
        # Set local data if successful
        self._data["phaseSetting"] = PHASES_STRINGS[phase]
        return True

    async def start_boost(self, amount):
        """Start boost"""
        if self.charge_mode not in ["Eco", "Eco+"]:
            return False
        await self._send_mode_command(f"0-10-{int(amount)}-0000")
        return True

    async def set_priority(self, priority):
        """Set device priority"""
        await self._connection.get(
            f"/cgi-set-priority-Z{self._serialno}-{int(priority)}"
        )
        self._data["pri"] = int(priority)
        return True

    async def start_smart_boost(self, amount, complete_by):
        """Start smart boost"""
        time = complete_by.replace(":", "")
        await self._send_mode_command(f"0-11-{int(amount)}-{time}")
        return True

    async def unlock(self):
        """Unlock"""
        await self._connection.get(f"/cgi-jlock-{self._serialno}-00000010")
        return True

    async def cancel_smartregs_charge_delay(self):
        """Cancel smart regs charge delay"""
        await self._connection.get(
            f"/cgi-cancel-smartregs-charge-delay-Z{self._serialno}"
        )
        return True
