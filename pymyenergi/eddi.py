from . import EDDI
from .base_device import MeteredDevice
from .base_device import scaled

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


class Eddi(MeteredDevice):
    """An Eddi, which heats water with surplus power."""

    @property
    def kind(self):
        return EDDI

    @property
    def prefix(self):
        return "E"

    @property
    def heater_priority(self):
        """Current heater priority"""
        return self._data.get("hpri")

    @property
    def hsk(self):
        """Heatsink temperature"""
        return scaled(self._data.get("hsk"), 10)

    @property
    def l1_phase(self):
        """What phase L1 is connected to"""
        return self._data.get("pha")

    @property
    def status(self):
        """Current status, one of STATES"""
        return self._name_of("sta", STATES)

    @property
    def consumed_session(self):
        """Energy diverted this session kWh"""
        return self._data.get("che")

    def _probe_temp(self, key):
        """Probe temperature, -1 if no probe is connected"""
        temp = self._data.get(key, -1)
        # The Eddi sends 127 for a probe that is not plugged in
        if temp == 127:
            return -1
        return temp

    @property
    def temp_1(self):
        """Temperature probe 1 temp, -1 if no probe"""
        return self._probe_temp("tp1")

    @property
    def temp_2(self):
        """Temperature probe 2 temp, -1 if no probe"""
        return self._probe_temp("tp2")

    @property
    def temp_name_1(self):
        """Name of heater 1"""
        return self._data.get("ht1")

    @property
    def temp_name_2(self):
        """Name of heater 2"""
        return self._data.get("ht2")

    @property
    def active_heater(self):
        """Active heater"""
        return self._data.get("hno")

    @property
    def remaining_boost_time(self):
        """For how much longer boost will be active in seconds"""
        return self._data.get("rbt", 0)

    @property
    def is_boosting(self):
        """Is a manual boost running"""
        return self._data.get("bsm", 0) == 1

    # The meaning of the following properties is unknown, names might change
    @property
    def r1a(self):
        """r1a?"""
        return self._data.get("r1a")

    @property
    def r2a(self):
        """r2a?"""
        return self._data.get("r2a")

    @property
    def r1b(self):
        """r1b?"""
        return self._data.get("r1b")

    async def set_operating_mode(self, mode: str):
        """Stopped or normal mode"""
        mode_int = EDDI_MODES.index(mode.capitalize())
        await self._send_command(f"/cgi-eddi-mode-E{self._serialno}-{mode_int}")
        if mode_int == MODE_STOPPED:
            self._data["sta"] = 6
        elif self._data.get("sta") == 6:
            # No longer stopped: show Paused until the next refresh
            self._data["sta"] = 1
        return True

    async def manual_boost(self, target: str, time: int):
        """Start manual boost of target for time minutes, less than 1 cancels"""
        target_int = BOOST_TARGETS[target.lower().replace(" ", "")]
        minutes = int(float(time))
        action = 10 if minutes >= 1 else 1
        await self._send_command(
            f"/cgi-eddi-boost-E{self._serialno}-{action}-{target_int}-{minutes}"
        )
        return True

    async def set_heater_priority(self, target: str):
        """Set which heater goes first"""
        target_int = BOOST_TARGETS[target.lower().replace(" ", "")]
        # The command repeats the current `cpm`, which the hub gives when asked
        response = await self._send_command(
            f"/cgi-set-heater-priority-E{self._serialno}"
        )
        cpm = response.get("cpm", 0)
        await self._send_command(
            f"/cgi-set-heater-priority-E{self._serialno}-{target_int}-{cpm}"
        )
        self._data["hpri"] = target_int
        return True

    def show(self, short_format=False):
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
            ret = ret + f"Boosting, {self.remaining_boost_time} miuntes left\n"
        ret = ret + self._show_clamps()
        if self.hsk is not None:
            ret = ret + f"Heatsink temperature: {self.hsk}C\n"
        if self.temp_1 != -1:
            ret = ret + f"Temp {self.temp_name_1}: {self.temp_1}C\n"
        if self.temp_2 != -1:
            ret = ret + f"Temp {self.temp_name_2}: {self.temp_2}C\n"
        ret = ret + self._show_energy()
        return ret
