from . import EDDI
from .base_device import MeteredDevice
from .base_device import scaled
from .base_device import unknown_choice
from .exceptions import unexpected_response
from .values import as_int

MODE_NORMAL = 1
MODE_STOPPED = 0
STATES = [
    "Unkn0",
    "Paused",
    "Unkn2",
    "Diverting",
    "Boosting",
    "Max temp reached",
    "Stopped",
]
BOOST_TARGETS = {"heater1": 1, "heater2": 2, "relay1": 11, "relay2": 12}
EDDI_MODES = ["Stopped", "Normal"]


def _target_code(target: str) -> int:
    """The code of a heater or relay, from a name like "heater1" or "Heater 1"."""
    code = BOOST_TARGETS.get(target.lower().replace(" ", ""))
    if code is None:
        raise unknown_choice("Target", BOOST_TARGETS, target)
    return code


class Eddi(MeteredDevice):
    """An Eddi, which heats water with surplus power."""

    @property
    def kind(self) -> str:
        return EDDI

    @property
    def prefix(self) -> str:
        return "E"

    @property
    def heater_priority(self) -> int | None:
        """Current heater priority"""
        return self._int("hpri")

    @property
    def hsk(self) -> float | None:
        """Heatsink temperature"""
        return scaled(self._float("hsk"), 10)

    @property
    def l1_phase(self) -> int | None:
        """What phase L1 is connected to"""
        return self._int("pha")

    @property
    def status(self) -> str | None:
        """Current status, one of STATES"""
        return self._name_of("sta", STATES)

    @property
    def consumed_session(self) -> float | None:
        """Energy diverted this session kWh"""
        return self._float("che")

    def _probe_temp(self, key: str) -> int:
        """Probe temperature, -1 if no probe is connected"""
        temp = self._int(key)
        # The Eddi sends 127 for a probe that is not plugged in
        if temp is None or temp == 127:
            return -1
        return temp

    @property
    def temp_1(self) -> int:
        """Temperature probe 1 temp, -1 if no probe"""
        return self._probe_temp("tp1")

    @property
    def temp_2(self) -> int:
        """Temperature probe 2 temp, -1 if no probe"""
        return self._probe_temp("tp2")

    @property
    def temp_name_1(self) -> str | None:
        """Name of heater 1"""
        return self._str("ht1")

    @property
    def temp_name_2(self) -> str | None:
        """Name of heater 2"""
        return self._str("ht2")

    @property
    def active_heater(self) -> int | None:
        """Active heater"""
        return self._int("hno")

    @property
    def remaining_boost_time(self) -> int:
        """For how much longer boost will be active in seconds"""
        return self._int("rbt") or 0

    @property
    def is_boosting(self) -> bool:
        """Is a manual boost running"""
        return self._int("bsm") == 1

    # The meaning of the following properties is unknown, names might change
    @property
    def r1a(self) -> int | None:
        """r1a?"""
        return self._int("r1a")

    @property
    def r2a(self) -> int | None:
        """r2a?"""
        return self._int("r2a")

    @property
    def r1b(self) -> int | None:
        """r1b?"""
        return self._int("r1b")

    async def set_operating_mode(self, mode: str) -> bool:
        """Stopped or normal mode"""
        if mode.capitalize() not in EDDI_MODES:
            raise unknown_choice("Mode", EDDI_MODES, mode)
        mode_int = EDDI_MODES.index(mode.capitalize())
        await self._send_command(f"/cgi-eddi-mode-E{self._serialno}-{mode_int}")
        if mode_int == MODE_STOPPED:
            self._data["sta"] = 6
        elif self._int("sta") == 6:
            # No longer stopped: show Paused until the next refresh
            self._data["sta"] = 1
        return True

    async def manual_boost(self, target: str, time: int) -> bool:
        """Start manual boost of target for time minutes, less than 1 cancels"""
        target_int = _target_code(target)
        minutes = max(int(float(time)), 0)
        action = 10 if minutes >= 1 else 1
        await self._send_command(
            f"/cgi-eddi-boost-E{self._serialno}-{action}-{target_int}-{minutes}"
        )
        return True

    async def set_heater_priority(self, target: str) -> bool:
        """Set which heater goes first"""
        target_int = _target_code(target)
        # The command repeats the current `cpm`, which the hub gives when asked
        url = f"/cgi-set-heater-priority-E{self._serialno}"
        response = await self._send_command(url)
        cpm = as_int(response.get("cpm", 0))
        if cpm is None or cpm < 0:
            raise unexpected_response(url, response)
        await self._send_command(
            f"/cgi-set-heater-priority-E{self._serialno}-{target_int}-{cpm}"
        )
        self._data["hpri"] = target_int
        return True

    def show(self, short_format: bool = False) -> str:
        """Returns a string with all data in human readable format"""
        ret = ""
        name = ""
        if self.name:
            name = f" {self.name}"
        ret = ret + f"Eddi S/N {self.serial_number}"
        ret = ret + f"{name} version {self.firmware_version}\n\n"
        if short_format:
            return ret
        ret = ret.center(80, "-") + "\n"
        ret = ret + f"Active heater:   {self.active_heater}\n"
        ret = ret + f"Eddi priority:   {self.priority}\n"
        ret = ret + f"Heater priority: {self.heater_priority}\n"
        if self.is_boosting:
            ret = ret + f"Boosting, {self.remaining_boost_time} seconds left\n"
        ret = ret + self._show_clamps()
        if self.hsk is not None:
            ret = ret + f"Heatsink temperature: {self.hsk}C\n"
        if self.temp_1 != -1:
            ret = ret + f"Temp {self.temp_name_1}: {self.temp_1}C\n"
        if self.temp_2 != -1:
            ret = ret + f"Temp {self.temp_name_2}: {self.temp_2}C\n"
        ret = ret + self._show_energy()
        return ret
