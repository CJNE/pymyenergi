import logging
import re
from typing import Any

from pymyenergi.connection import Connection

from . import ZAPPI
from .base_device import MeteredDevice
from .base_device import not_negative
from .base_device import scaled
from .base_device import unknown_choice
from .exceptions import MyenergiException
from .exceptions import UnsupportedCommand
from .export_margin import ExportMarginMixin
from .values import shown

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


def _hhmm(text: str) -> str:
    """A time as the hub takes it, "0700", from "07:00", "7:00", "0700" or "07:00:00"."""
    match = re.fullmatch(r"(\d{1,2}):?(\d{2})(?::\d{2})?", text)
    if match:
        hour, minute = int(match[1]), int(match[2])
        if hour < 24 and minute < 60:
            return f"{hour:02d}{minute:02d}"
    raise ValueError(f"Time must be HH:MM, got {text!r}")


class Zappi(ExportMarginMixin, MeteredDevice):
    """A Zappi, a car charger."""

    def __init__(
        self,
        connection: Connection,
        serialno: int | str,
        data: dict[str, Any] | None = None,
    ) -> None:
        self.boost_data: Any = {}
        super().__init__(connection, serialno, data)

    async def refresh(self) -> None:
        """Refresh device data, and the boost timers when they can be read"""
        await super().refresh()
        try:
            self.boost_data = await self.fetch_boost_data()
        except MyenergiException as err:
            _LOGGER.debug("Could not read the boost timers: %s", err)

    async def refresh_extra(self) -> None:
        """Read the settings that only the app has, if there is an app login"""
        await self._refresh_export_margin()

    async def fetch_boost_data(self) -> Any:
        """Read the boost timers"""
        return await self._connection.get(
            f"/cgi-boost-time-{self.prefix}{self._serialno}"
        )

    @property
    def kind(self) -> str:
        return ZAPPI

    @property
    def prefix(self) -> str:
        return "Z"

    @property
    def charge_mode(self) -> str | None:
        """Charge mode, one of Fast, Eco, Eco+ and Stopped"""
        return self._name_of("zmo", CHARGE_MODES)

    @property
    def charge_added(self) -> float | None:
        """Charge added this session in kWh"""
        return self._float("che")

    @property
    def is_dst(self) -> bool:
        """Is DST in use"""
        return self._int("dst") == 1

    @property
    def status(self) -> str | None:
        """Current status, one of STA_STATUS"""
        return self._name_of("sta", STA_STATUS)

    @property
    def app_status(self) -> str | None:
        """Status as the myenergi app shows it, None for a code it does not name

        More detailed than `status`, for example "Phase switching in progress".
        """
        zsh = self._int("zsh")
        if zsh == 6:
            if self.locked and not self.charge_session_allowed:
                return "Zappi locked"
            return self._name_of("sta", STA_APP_STATUS) or "Waiting for EV"
        # Not `zsh`: a code that was sent but is unusable must not read as "no code"
        if self._data.get("zsh") is None:
            return self._name_of("sta", STA_APP_STATUS)
        return self._name_of("zsh", ZSH_STATUS)

    @property
    def active_boost(self) -> str | None:
        """Running boost: Manual, Smart, Timer or "None"; None without boost flags"""
        flags = {"Manual": "bsm", "Smart": "bss", "Timer": "bst"}
        for boost, key in flags.items():
            if self._int(key) == 1:
                return boost
        values = [self._int(key) for key in flags.values() if key in self._data]
        return "None" if values and all(value == 0 for value in values) else None

    @property
    def fault(self) -> str | None:
        """Text of the current fault, None when there is no fault"""
        zsh = self._int("zsh")
        if zsh is None or zsh not in ZSH_FAULTS:
            return None
        return ZSH_STATUS[zsh]

    @property
    def plugged_in(self) -> bool | None:
        """Is a vehicle plugged in, None on a fault or an unknown plug state"""
        # "U" has an empty name, a code without a name gives None
        if not self._name_of("pst", PLUG_STATES) or self._data["pst"] == "F":
            return None
        return self._data["pst"] != "A"

    @property
    def is_charging(self) -> bool | None:
        """Is the vehicle charging, in any charge mode or boost"""
        pst = self._data.get("pst")
        return None if pst is None else pst == "C2"

    @property
    def plug_status(self) -> str:
        """Plug status, one of PLUG_STATES, "" when it is unknown"""
        return self._name_of("pst", PLUG_STATES, "U") or ""

    @property
    def l1_phase(self) -> int | None:
        """What phase L1 is connected to"""
        return self._int("pha")

    def _lock_flag(self, bit: int) -> bool | None:
        """One flag of the lock settings, None if they were not sent"""
        flags = self._int("lck")
        if flags is None:
            return None
        return flags >> bit & 1 == 1

    @property
    def locked(self) -> bool | None:
        """Lock status"""
        return self._lock_flag(0)

    @property
    def lock_when_pluggedin(self) -> bool | None:
        """Lock when plugged in status"""
        return self._lock_flag(1)

    @property
    def lock_when_unplugged(self) -> bool | None:
        """Lock when unplugged status"""
        return self._lock_flag(2)

    @property
    def charge_when_locked(self) -> bool | None:
        """Charge when locked enabled"""
        return self._lock_flag(3)

    @property
    def charge_session_allowed(self) -> bool | None:
        """Allow charge override"""
        return self._lock_flag(4)

    @property
    def minimum_green_level(self) -> int | None:
        """Minimum green level"""
        return self._int("mgl")

    @property
    def battery_discharge_enabled(self) -> bool | None:
        """Whether a Libbi may supply this Zappi"""
        return self._bool("batteryDischargeEnabled")

    @property
    def smart_boost_start_hour(self) -> int | None:
        """Smart boost starting at hour, None if the Zappi does not send it"""
        return self._int("sbh")

    @property
    def smart_boost_start_minute(self) -> int | None:
        """Smart boost starting at minute"""
        return self._int("sbm")

    @property
    def smart_boost_amount(self) -> int | None:
        """Smart boost amount of energy to add"""
        return self._int("sbk")

    @property
    def energy_boost(self) -> float | None:
        """Device boosted energy from history data"""
        return self.history_data.get("device_boosted")

    @property
    def boost_amount(self) -> int | None:
        """Boost amount of energy to add"""
        return self._int("tbk")

    # Raw values, some of unknown purpose; docs/api-fields.md has what is known
    @property
    def bst(self) -> int | None:
        return self._int("bst")

    @property
    def bsm(self) -> int | None:
        """Boost mode maybe, turns 1 when manual boosting"""
        return self._int("bsm")

    @property
    def bss(self) -> int | None:
        return self._int("bss")

    @property
    def tz(self) -> int | None:
        return self._int("tz")

    @property
    def pwm(self) -> float | None:
        return scaled(self._float("pwm"), 100)

    @property
    def zs(self) -> int | None:
        return self._int("zs")

    @property
    def rac(self) -> int | None:
        return self._int("rac")

    @property
    def rrac(self) -> int | None:
        return self._int("rrac")

    @property
    def zsh(self) -> int | None:
        return self._int("zsh")

    @property
    def zsl(self) -> int | None:
        return self._int("zsl")

    @property
    def num_phases(self) -> str:
        return self._name_of("phaseSetting", PHASES_STATES) or ""

    @property
    def update_available(self) -> bool:
        return self._bool("newBootloaderAvailable") or False

    @property
    def rdc(self) -> int | None:
        return self._int("rdc")

    @property
    def smartregs_charge_delay(self) -> str:
        """Smart regs charge delay"""
        zsh = self._int("zsh")
        if zsh is None:
            return "No Delay"
        return ZSH_CHARGE_DELAY.get(zsh, "No Delay")

    @property
    def being_tampered_with(self) -> bool:
        """Being tampered with (Is front cover removed)"""
        return self._bool("beingTamperedWith") or False

    def show(self, short_format: bool = False) -> str:
        """Returns a string with all data in human readable format"""
        ret = self._show_name()
        ret = ret + f" version {shown(self.firmware_version)}"
        if self.update_available:
            ret = ret + " (update available)"
        if short_format:
            return ret
        ret = ret.center(80, "-") + "\n"
        ret = ret + f"Status: {shown(self.status)}\n"
        ret = ret + f"Plug status: {shown(self.plug_status)}\n"
        ret = ret + f"Locked: {shown(self.locked)}\n"
        ret = ret + f"Charge added: {shown(self.charge_added)}\n"
        ret = ret + f"Priority: {shown(self.priority)}\n"
        ret = (
            ret
            + f"Charge mode: {shown(self.charge_mode)} {shown(self.num_phases)} phase\n"
        )
        ret = ret + f"PWM: {shown(self.pwm, '%')}\n"
        ret = ret + "\n"
        ret = ret + f"Lock when plugged in   : {shown(self.lock_when_pluggedin)}\n"
        ret = ret + f"Lock when unplugged    : {shown(self.lock_when_unplugged)}\n"
        ret = ret + f"Charge when locked     : {shown(self.charge_when_locked)}\n"
        ret = ret + f"Charge session allowed : {shown(self.charge_session_allowed)}\n"
        ret = ret + "\n"
        ret = ret + self._show_clamps()
        ret = ret + "\n"
        ret = ret + f"Supply voltage: {shown(self.supply_voltage, 'V')}\n"
        ret = ret + f"Line frequency: {shown(self.supply_frequency, 'Hz')}\n"
        ret = ret + f"L1 phase: {shown(self.l1_phase)}\n"
        ret = ret + "Power:\n"
        ret = ret + f"  Grid      : {shown(self.power_grid, 'W')}\n"
        ret = ret + f"  Generated : {shown(self.power_generated, 'W')}\n"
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
        ret = ret + f"Minimum green level: {shown(self.minimum_green_level, '%')}\n"
        ret = ret + f"Smartregs charge delay: {self.smartregs_charge_delay}\n"
        ret = ret + f"Being tampered with: {self.being_tampered_with}\n"
        ret = ret + self._show_export_margin()
        return ret

    @property
    def is_zappi_3(self) -> bool:
        """Is this a Zappi 3, told by the product code starting its firmware version"""
        return str(self.firmware_version).startswith("5500S")

    @property
    def charge_modes(self) -> list[str]:
        """The charge modes this Zappi has"""
        if self.is_zappi_3:
            return ["Fast", "Eco+"]
        return CHARGE_MODES[1:]

    def _refuse_on_zappi_3(self) -> None:
        """Raise for a command that a Zappi 3 accepts and then ignores"""
        if self.is_zappi_3:
            raise UnsupportedCommand("This device does not support this command")

    async def _send_mode_command(self, values: str) -> None:
        """Send a mode or boost command"""
        self._refuse_on_zappi_3()
        await self._send_command(f"/cgi-zappi-mode-Z{self._serialno}-{values}")

    async def stop_charge(self) -> bool:
        """Stop charge"""
        await self._send_mode_command("4-0-0-0000")
        # Set local data if successful
        self._data["zmo"] = CHARGE_MODES.index("Stopped")
        return True

    async def stop_boost(self) -> bool:
        """Stop a running boost"""
        await self._send_mode_command("0-2-0-0000")
        return True

    async def set_charge_mode(self, mode: str) -> bool:
        """Set charge mode, one of Fast, Eco, Eco+ or Stopped"""
        # CHARGE_MODES[0] is the placeholder "None", which is not a mode
        if mode.capitalize() not in CHARGE_MODES[1:]:
            raise unknown_choice("Charge mode", CHARGE_MODES[1:], mode)
        mode_int = CHARGE_MODES.index(mode.capitalize())
        # A Zappi 3 ignores the command, but it may already be in this mode
        if self.is_zappi_3 and CHARGE_MODES[mode_int] == self.charge_mode:
            return True
        await self._send_mode_command(f"{mode_int}-0-0-0000")
        # Set local data if successful
        self._data["zmo"] = mode_int
        return True

    async def set_minimum_green_level(self, level: int) -> bool:
        """Set minimum green level 0-100"""
        # float() for the sign: int() turns -0.5 into 0
        if float(level) < 0 or (level := int(level)) > 100:
            raise ValueError("Minimum green level must be 0-100")
        await self._send_command(f"/cgi-set-min-green-Z{self._serialno}-{level}")
        # Set local data if successful
        self._data["mgl"] = level
        return True

    async def set_battery_discharge(self, enabled: bool) -> bool:
        """Let a Libbi supply this Zappi, or not"""
        state = "true" if enabled else "false"
        await self._send_command(f"/cgi-batt-discharge-Z{self._serialno}-{state}")
        # Set local data if successful
        self._data["batteryDischargeEnabled"] = bool(enabled)
        return True

    async def set_phase_setting(self, phase: str) -> bool:
        """Set phase setting, can be set 1/3/auto"""
        phasesetting_int = PHASE_SETTING.get(phase)
        if phasesetting_int is None:
            raise unknown_choice("Phase setting", PHASE_SETTING, phase)
        self._refuse_on_zappi_3()
        await self._send_command(
            f"/cgi-zappi-phase-setting-Z{self._serialno}-{phasesetting_int}"
        )
        # Set local data if successful
        self._data["phaseSetting"] = PHASES_STRINGS[phase]
        return True

    async def start_boost(self, amount: int) -> bool:
        """Start a manual boost of `amount` kWh. Returns False in another mode than Eco or Eco+."""
        # Before the mode check: changing mode would not make boost work
        self._refuse_on_zappi_3()
        if self.charge_mode not in ["Eco", "Eco+"]:
            return False
        amount = not_negative(amount, "Boost amount")
        await self._send_mode_command(f"0-10-{amount}-0000")
        return True

    async def start_smart_boost(self, amount: int, complete_by: str) -> bool:
        """Start a smart boost of `amount` kWh, ready at `complete_by` ("HH:MM")"""
        amount = not_negative(amount, "Boost amount")
        await self._send_mode_command(f"0-11-{amount}-{_hhmm(complete_by)}")
        return True

    async def unlock(self) -> bool:
        """Unlock the Zappi for this session"""
        await self._send_command(f"/cgi-jlock-{self._serialno}-00000010")
        return True

    async def cancel_smartregs_charge_delay(self) -> bool:
        """Cancel smart regs charge delay"""
        await self._send_command(
            f"/cgi-cancel-smartregs-charge-delay-Z{self._serialno}"
        )
        return True
