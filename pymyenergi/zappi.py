import logging
from collections.abc import Hashable

from pymyenergi.connection import Connection

from . import ZAPPI
from .base_device import BaseDevice
from .base_device import MeteredDeviceMixin
from .base_device import SixClampsMixin
from .base_device import scaled
from .exceptions import UnsupportedCommand
from .export_margin import ExportMarginMixin

_LOGGER = logging.getLogger(__name__)

CHARGE_MODES = ["None", "Fast", "Eco", "Eco+", "Stopped"]
STA_STATUS = ["Unkn0", "Paused", "Unkn2", "Charging", "Boosting", "Completed"]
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
ZSH_CHARGE_DELAY = {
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
    11: "Check RCD",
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
    54: "Waiting",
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
# The app's text by `sta`, used without zsh, and for zsh 6 when a charge is allowed
STA_APP_STATUS = {
    1: "Waiting for surplus",
    2: "Waiting for surplus",
    3: "Charging",
    4: "Boosting",
    5: "EV is full",
}
# Names that earlier releases had, kept for callers
STATES = STA_STATUS
APP_STATES = ZSH_STATUS
APP_STATES_BY_STA = STA_APP_STATUS
SMARTREGS_CHARGE_DELAY_STATES = ZSH_CHARGE_DELAY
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


class Zappi(ExportMarginMixin, SixClampsMixin, MeteredDeviceMixin, BaseDevice):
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
    def charge_mode(self):
        """Charge mode, one of Fast, Eco, Eco+ and Stopped"""
        return self._name_of("zmo", CHARGE_MODES)

    @property
    def charge_added(self):
        """Charge added this session in kWh"""
        return self._data.get("che")

    @property
    def is_dst(self):
        """Is DST in use"""
        return self._data.get("dst") == 1

    @property
    def status(self):
        """Current status, one of Paused, Charging or Completed"""
        return self._name_of("sta", STA_STATUS)

    @property
    def app_status(self):
        """Status as the myenergi app shows it, None for a code it does not name

        More detailed than `status`, for example "Phase switching in progress".
        """
        zsh = self._data.get("zsh")
        if zsh == 6:
            if self.locked and not self.charge_session_allowed:
                return "Zappi locked"
            return self._name_of("sta", STA_APP_STATUS) or "Waiting for EV"
        if zsh is None:
            return self._name_of("sta", STA_APP_STATUS)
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
        if not isinstance(zsh, Hashable) or zsh not in ZSH_FAULTS:
            return None
        return ZSH_STATUS[zsh]

    @property
    def plugged_in(self):
        """Is a vehicle plugged in, None on a fault or an unknown plug state"""
        # "U" has an empty name, a code without a name gives None
        if not self._name_of("pst", PLUG_STATES) or self._data["pst"] == "F":
            return None
        return self._data["pst"] != "A"

    @property
    def is_charging(self):
        """Is the vehicle charging, in any charge mode or boost"""
        pst = self._data.get("pst")
        return None if pst is None else pst == "C2"

    @property
    def plug_status(self):
        """Plug status, one of EV Disconnected, EV Connected, Waiting for EV, EV Ready to charge, Charging or Fault"""
        return self._name_of("pst", PLUG_STATES, "U") or ""

    @property
    def priority(self):
        """Charger priority"""
        return self._data.get("pri")

    @property
    def l1_phase(self):
        """What phase L1 is connected to"""
        return self._data.get("pha")

    def _lock_flag(self, bit):
        """One flag of the lock settings, None if they were not sent"""
        flags = self._data.get("lck")
        if flags is None:
            return None
        return flags >> bit & 1 == 1

    @property
    def locked(self):
        """Lock status"""
        return self._lock_flag(0)

    @property
    def lock_when_pluggedin(self):
        """Lock when plugged in status"""
        return self._lock_flag(1)

    @property
    def lock_when_unplugged(self):
        """Lock when unplugged status"""
        return self._lock_flag(2)

    @property
    def charge_when_locked(self):
        """Charge when locked enabled"""
        return self._lock_flag(3)

    @property
    def charge_session_allowed(self):
        """Allow charge override"""
        return self._lock_flag(4)

    @property
    def minimum_green_level(self):
        """Minimum green level"""
        return self._data.get("mgl")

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
        return self.history_data.get("device_boosted")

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
        return scaled(self._data.get("pwm"), 100)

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
        if not isinstance(self.zsh, Hashable):
            return "No Delay"
        return ZSH_CHARGE_DELAY.get(self.zsh, "No Delay")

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
        ret = ret + self._show_energy()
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

    @property
    def is_zappi_3(self):
        """Is this a Zappi 3, told by the product code starting its firmware version"""
        return str(self.firmware_version).startswith("5500S")

    @property
    def charge_modes(self):
        """The charge modes this Zappi has"""
        if self.is_zappi_3:
            return ["Fast", "Eco+"]
        return CHARGE_MODES[1:]

    def _refuse_on_zappi_3(self):
        """Raise for a command that a Zappi 3 accepts and then ignores"""
        if self.is_zappi_3:
            raise UnsupportedCommand("A Zappi 3 ignores this command")

    async def _send_mode_command(self, values):
        """Send a mode or boost command"""
        self._refuse_on_zappi_3()
        await self._send_command(f"/cgi-zappi-mode-Z{self._serialno}-{values}")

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
        # CHARGE_MODES[0] is the placeholder "None", which is not a mode
        if mode.capitalize() not in CHARGE_MODES[1:]:
            modes = ", ".join(CHARGE_MODES[1:])
            raise ValueError(f"Charge mode must be one of {modes}, got {mode!r}")
        mode_int = CHARGE_MODES.index(mode.capitalize())
        # A Zappi 3 ignores the command, but it may already be in this mode
        if self.is_zappi_3 and CHARGE_MODES[mode_int] == self.charge_mode:
            return True
        await self._send_mode_command(f"{mode_int}-0-0-0000")
        # Set local data if successful
        self._data["zmo"] = mode_int
        return True

    async def set_minimum_green_level(self, level):
        """Set minimum green level 0-100"""
        level = int(level)
        if not 0 <= level <= 100:
            raise ValueError("Minimum green level must be 0-100")
        await self._send_command(f"/cgi-set-min-green-Z{self._serialno}-{level}")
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
        self._refuse_on_zappi_3()
        await self._send_command(
            f"/cgi-zappi-phase-setting-Z{self._serialno}-{phasesetting_int}"
        )
        # Set local data if successful
        self._data["phaseSetting"] = PHASES_STRINGS[phase]
        return True

    async def start_boost(self, amount):
        """Start boost"""
        # Before the mode check: changing mode would not make boost work
        self._refuse_on_zappi_3()
        if self.charge_mode not in ["Eco", "Eco+"]:
            return False
        await self._send_mode_command(f"0-10-{int(amount)}-0000")
        return True

    async def start_smart_boost(self, amount, complete_by):
        """Start smart boost"""
        time = complete_by.replace(":", "")
        await self._send_mode_command(f"0-11-{int(amount)}-{time}")
        return True

    async def unlock(self):
        """Unlock"""
        await self._send_command(f"/cgi-jlock-{self._serialno}-00000010")
        return True

    async def cancel_smartregs_charge_delay(self):
        """Cancel smart regs charge delay"""
        await self._send_command(
            f"/cgi-cancel-smartregs-charge-delay-Z{self._serialno}"
        )
        return True
