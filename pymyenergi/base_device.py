import logging
from abc import ABC
from abc import abstractmethod
from collections import Counter
from collections.abc import Callable
from collections.abc import Hashable
from collections.abc import Iterable
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from typing import Any

from pymyenergi.connection import Connection
from pymyenergi.exceptions import MyenergiException
from pymyenergi.exceptions import unexpected_response

from . import HOUR
from . import MINUTE
from .values import as_bool
from .values import as_float
from .values import as_int
from .values import as_str
from .values import shown

_LOGGER = logging.getLogger(__name__)

ISSUES_URL = "https://github.com/CJNE/pymyenergi/issues"

# A device may miss a reply; after this long its old values are not used
MISSING_DEVICE_GRACE = timedelta(minutes=5)

# The hub sends energy in joules (watt seconds)
JOULES_PER_KWH = 3_600_000

# The field cmt counts up while myenergi sends a command to the device. It is 0
# for a moment when a new command follows one that is still being sent.
COMMAND_STATUS = dict.fromkeys(range(253), "Sending") | {253: "Failed", 254: "Done"}
NO_COMMAND = 255


class CT:
    """A current transformer (CT) clamp"""

    def __init__(
        self, name: str, value: int | None = 0, phase: int | None = None
    ) -> None:
        self._name = name
        self._value = value
        self._phase = phase

    @property
    def name(self) -> str:
        """Name of CT clamp"""
        return self._name

    @property
    def name_as_key(self) -> str:
        """Snake case version of name"""
        return "ct_" + self._name.replace(" ", "_").lower()

    @property
    def power(self) -> int | None:
        """Power reading of CT clamp in W, None if it was not sent"""
        return self._value

    @property
    def phase(self) -> int | None:
        """What phase the CT is assigned to"""
        return self._phase

    @property
    def is_assigned(self) -> bool:
        """Is the CT assigned?"""
        return self.name != "None"

    @property
    def is_generation(self) -> bool:
        """Does the CT measure generation?"""
        return "generation" in self._name.lower()

    @property
    def is_grid(self) -> bool:
        """Does the CT measure the grid?"""
        return "grid" in self._name.lower()


def start_of_today() -> datetime:
    """Midnight UTC, where the energy of today starts"""
    return datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)


def name_at(names: list[str], code: Any) -> str | None:
    """The name for a status code from the API, or None if the code is unknown."""
    if not isinstance(code, int):
        # Missing (None) or not a number
        return None
    if code < 0 or code >= len(names):
        # Outside the known list
        return None
    return names[code]


def add_power(total: int | None, power: int | None) -> int | None:
    """Add a power reading to a total. A missing one (None) does not count as 0."""
    if power is None:
        return total
    if total is None:
        return power
    return total + power


def scaled(value: float | None, divisor: int) -> float | None:
    """A number from the API in its normal unit, None if it was not sent."""
    if value is None:
        return None
    return value / divisor


def not_negative(number: float | str, what: str) -> int:
    """A whole number for a command, refused below 0."""
    # Checked before int(), which turns -0.5 into 0
    if float(number) < 0:
        raise ValueError(f"{what} can't be negative, got {number}")
    return int(number)


def unknown_choice(what: str, names: Iterable[str], given: str) -> ValueError:
    """The error for a mode or another choice that a device does not have."""
    return ValueError(f"{what} must be one of {', '.join(names)}, got {given!r}")


class BaseDevice(ABC):
    """Base class for myenergi devices"""

    _ct_count = 3
    # From when the energy in history_data counts, None until it has been read
    history_start: datetime | None = None

    def __init__(
        self,
        connection: Connection,
        serialno: int | str,
        data: dict[str, Any] | None = None,
    ) -> None:
        self._connection = connection
        self._serialno = serialno
        self._data = data or {}
        self._name: str | None = None
        self._warned_values: set[tuple[str, str]] = set()
        # Set while the hub's replies leave this device out: its data is old
        self.missing_since: datetime | None = None
        self.is_vhub_enabled = as_bool(self._data.get("isVHubEnabled")) or False
        self.ct_groups: dict[str, int | None] = {}
        self.refresh_ct_groups()

    def _name_of(
        self, key: str, names: list[str] | dict[Any, str], default: Any = None
    ) -> str | None:
        """The name in `names` (list or dict) for the value the API sends in `key`.

        `default` is used when the API leaves the key out. A value without a
        name is logged as a warning.
        """
        value = self._data.get(key, default)
        # A code is a whole number, also when sent as text. True and False are not.
        code = as_int(value)
        if code is None and not isinstance(value, bool):
            code = value
        if isinstance(names, list):
            name = name_at(names, code)
        else:
            name = names.get(code) if isinstance(code, Hashable) else None
        # "Unkn0" and "Unkn2" in the status lists are placeholders, not names
        if value not in (None, "") and (name is None or name.startswith("Unkn")):
            self._warn_unknown_value(key, value)
        return name

    def _typed[T](self, key: str, convert: Callable[[Any], T | None]) -> T | None:
        """The value the API sends in `key`, converted to the type of `convert`.

        None if it was not sent. One that cannot be converted is None too, and
        is logged as a warning.
        """
        value = self._data.get(key)
        result = convert(value)
        if result is None and value not in (None, ""):
            self._warn_unknown_value(key, value)
        return result

    def _int(self, key: str) -> int | None:
        return self._typed(key, as_int)

    def _float(self, key: str) -> float | None:
        return self._typed(key, as_float)

    def _str(self, key: str) -> str | None:
        return self._typed(key, as_str)

    def _bool(self, key: str) -> bool | None:
        return self._typed(key, as_bool)

    def _warn_unknown_value(self, key: str, value: Any) -> None:
        """Warn when a value appears, not on every poll while it stays."""
        seen = (key, repr(value))
        if seen in self._warned_values:
            return
        self._warned_values.add(seen)
        # No serial number: a Zappi or Eddi can also be the hub
        _LOGGER.warning(
            "Unknown value from the myenergi %s: %s=%r. Please report it at %s",
            self.kind,
            key,
            value,
            ISSUES_URL,
        )

    @property
    def is_gone(self) -> bool:
        """Whether it has been missing from the replies too long to use its values"""
        if self.missing_since is None:
            return False
        return datetime.now(UTC) - self.missing_since >= MISSING_DEVICE_GRACE

    @property
    @abstractmethod
    def kind(self) -> str:
        """What kind of device"""

    @property
    @abstractmethod
    def prefix(self) -> str:
        """Device prefix used in api calls"""

    def _create_ct(self, ct_number: int) -> CT:
        """Create a CT from data"""
        name = self._str(f"ectt{ct_number}")
        return CT(
            "None" if name is None else name,
            self._int(f"ectp{ct_number}"),
            self._int(f"ect{ct_number}p"),
        )

    async def _send_command(self, url: str) -> Any:
        """Send a command to the hub; raise if it refuses. Returns the reply."""
        reply = await self._connection.get(url)
        status = reply.get("status", 0) if isinstance(reply, dict) else 0
        _LOGGER.debug("Command reply status: %s", status)
        # A refusal is HTTP 200 with a status other than 0
        if str(status) != "0":
            raise MyenergiException(f"COMMAND_REFUSED_{status}")
        return reply

    async def fetch_data(self) -> dict[str, Any]:
        """Fetch data from myenergi"""
        url = f"/cgi-jstatus-{self.prefix}{self._serialno}"
        response = await self._connection.get(url)
        devices = response.get(self.kind) if isinstance(response, dict) else None
        # An error object, another shape or an empty list: no device data
        if not isinstance(devices, list) or not devices:
            raise unexpected_response(url, response)
        if not isinstance(devices[0], dict):
            raise unexpected_response(url, response)
        return devices[0]

    async def app_settings(self) -> Any:
        """The device's settings as the app reads them. Needs the app login.

        May hold PIN codes: never log it.
        """
        return await self._connection.trpc_get(
            "device.userDeviceSettings.getSettings",
            {"deviceSerialNo": str(self._serialno)},
        )

    async def energy_today(self, raw_response: bool = False) -> Any:
        """Energy since midnight UTC, see fetch_history_data"""
        return await self.history_energy_hours(start_of_today(), 24, raw_response)

    async def history_energy_minutes(
        self,
        date_from: datetime | None,
        how_long: int = 1440,
        raw_response: bool = False,
    ) -> Any:
        """Energy over a number of minutes, see fetch_history_data"""
        if date_from is None:
            date_from = datetime.now(UTC) - timedelta(minutes=how_long)
        return await self.fetch_history_data(date_from, how_long, MINUTE, raw_response)

    async def history_energy_hours(
        self, date_from: datetime | None, how_long: int = 24, raw_response: bool = False
    ) -> Any:
        """Energy over a number of hours, see fetch_history_data"""
        if date_from is None:
            date_from = datetime.now(UTC) - timedelta(hours=how_long)
        return await self.fetch_history_data(date_from, how_long, HOUR, raw_response)

    async def fetch_history_data(
        self,
        date_from: datetime,
        how_long: int,
        resolution: str,
        raw_response: bool = False,
    ) -> Any:
        """Energy in kWh over `how_long` minutes or hours from a UTC time.

        With raw_response the rows are returned as the hub sends them.
        """
        device = f"{self.prefix}{self._serialno}"
        day = f"{date_from.year}-{date_from.month}-{date_from.day}"
        if resolution == MINUTE:
            url = f"/cgi-jday-{device}-{day}-{date_from.hour}-0-{how_long}"
        else:
            url = f"/cgi-jdayhour-{device}-{day}-{date_from.hour}-{how_long}"
        _LOGGER.debug("Fetching %s history data for %s", resolution, self.kind)
        response = await self._connection.get(url)
        rows = None
        if isinstance(response, dict):
            rows = response.get(f"U{self._serialno}")
        if not isinstance(rows, list):
            raise unexpected_response(url, response)
        if raw_response:
            return rows

        def total(*keys: str) -> float:
            """Total of these keys over all rows, in kWh"""
            joules = sum(row.get(key, 0) for row in rows for key in keys)
            return joules / JOULES_PER_KWH

        def clamp_energy(number: int) -> float | None:
            """Net energy of a clamp in kWh, None if no row holds it"""
            positive, negative = f"pect{number}", f"nect{number}"
            net = total(positive) - total(negative)
            sent = any(positive in row or negative in row for row in rows)
            return net if sent else None

        try:
            boosted = round(total("h1b", "h2b", "h3b"), 2)
            green = round(total("h1d", "h2d", "h3d"), 2)
            energy: dict[str, float | None] = {
                "generated": round(total("gep"), 2),
                "grid_import": round(total("imp"), 2),
                "grid_export": round(total("exp"), 2),
                "battery_charge": round(total("bcp1"), 2),
                "battery_discharge": round(total("bdp1"), 2),
                "inverter_export": round(total("ive1"), 2),
                "inverter_import": round(total("ivi1"), 2),
                "device_boosted": boosted,
                "device_green": green,
                "device_total": boosted + green,
            }
            if resolution == MINUTE:
                energy["pv_total"] = round(total("pvp1"), 2)
            # Clamps of one kind add up: a 3-phase grid has three
            kinds: dict[str, float | None] = {}
            for number, clamp in enumerate(self.clamps, start=1):
                net = clamp_energy(number)
                if clamp.is_assigned:
                    key = clamp.name_as_key
                    kinds.setdefault(key, None)
                    if net is not None:
                        kinds[key] = (kinds[key] or 0) + net
            # The hourly history has no clamp fields, but the grid clamps
            # measure the same as the import and export fields
            if "ct_grid" in kinds and kinds["ct_grid"] is None:
                kinds["ct_grid"] = total("imp") - total("exp")
            for key, net in kinds.items():
                energy[key] = None if net is None else round(net, 2)
        except (AttributeError, TypeError) as err:
            # A row that is not an object, or a value that is not a number
            raise unexpected_response(url, response) from err
        return energy

    @property
    def name(self) -> str | None:
        """Name of device"""
        return self._name

    @name.setter
    def name(self, value: str | None) -> None:
        self._name = value

    @property
    def serial_number(self) -> int | None:
        """Serial Number"""
        # No warning for an odd one: a serial number is never logged
        return as_int(self._data.get("sno"))

    @property
    def firmware_version(self) -> str | None:
        """Firmware version"""
        return self._str("fwv")

    @property
    def date(self) -> str | None:
        """Device date"""
        return self._str("dat")

    @property
    def time(self) -> str | None:
        """Device time"""
        return self._str("tim")

    @property
    def clamps(self) -> list[CT]:
        """All CT clamps of the device, also the ones that are not assigned"""
        return [self._create_ct(number) for number in range(1, self._ct_count + 1)]

    @property
    def ct1(self) -> CT:
        """Current transformer 1"""
        return self._create_ct(1)

    @property
    def ct2(self) -> CT:
        """Current transformer 2"""
        return self._create_ct(2)

    @property
    def ct3(self) -> CT:
        """Current transformer 3"""
        return self._create_ct(3)

    @property
    def ct_keys(self) -> dict[str, int]:
        """How many clamps there are of each kind, for example {"ct_grid": 3}"""
        return dict(Counter(ct.name_as_key for ct in self.clamps if ct.is_assigned))

    def refresh_ct_groups(self) -> None:
        """Add up the power of the clamps of each kind"""
        groups: dict[str, int | None] = {}
        for ct in self.clamps:
            if ct.is_assigned:
                key = ct.name_as_key
                groups[key] = add_power(groups.get(key), ct.power)
        self.ct_groups = groups

    @property
    def data(self) -> dict[str, Any]:
        """All device data"""
        return self._data

    @data.setter
    def data(self, value: dict[str, Any]) -> None:
        """Set all device data"""
        # Forget warned values that are gone, to warn again when they come back.
        # The old data counts too: a command may have replaced the value there.
        self._warned_values = {
            (key, seen)
            for key, seen in self._warned_values
            if repr(self._data.get(key)) == seen and repr(value.get(key)) == seen
        }
        self._data = value
        self.is_vhub_enabled = as_bool(value.get("isVHubEnabled")) or False
        self.refresh_ct_groups()

    async def refresh_history_data(
        self, from_date: datetime, how_long: int, resolution: str
    ) -> None:
        """Refresh device history data"""
        self.history_data = await self.fetch_history_data(
            from_date, how_long, resolution
        )
        self.history_start = from_date

    async def refresh(self) -> None:
        """Refresh device data"""
        self.data = await self.fetch_data()

    async def refresh_extra(self) -> None:  # noqa: B027  (optional, so not abstract)
        """Read the settings that only the app has; the Zappi and Libbi have some"""

    @abstractmethod
    def show(self, short_format: bool = False) -> str:
        """All data in human readable format, or only the name in short"""

    def _show_clamps(self) -> str:
        """The clamp lines of show(); CT4 to CT6 only when they are assigned"""
        text = ""
        for number, ct in enumerate(self.clamps, start=1):
            if number > 3 and not ct.is_assigned:
                continue
            text += f"CT {number} {ct.name} {shown(ct.power, 'W')}"
            if ct.phase is not None:
                text += f" phase {ct.phase}"
            text += "\n"
        return text

    def _show_name(self) -> str:
        """Kind, serial number and name, the first words of show()"""
        name = f" {self.name}" if self.name else ""
        return f"{self.kind.capitalize()} S/N {self.serial_number}{name}"

    def __str__(self) -> str:
        return f"{self.kind} S/N: {self._serialno}"

    def __repr__(self) -> str:
        return f"{self.kind}-{self._serialno}"


class MeteredDevice(BaseDevice):
    """Shared by the Zappi, Eddi and Libbi: six clamps, readings and energy history.

    The Harvi only has clamps, and three of them.
    """

    _ct_count = 6

    def __init__(
        self,
        connection: Connection,
        serialno: int | str,
        data: dict[str, Any] | None = None,
    ) -> None:
        self.history_data: dict[str, float | None] = {}
        super().__init__(connection, serialno, data)

    @property
    def ct4(self) -> CT:
        """Current transformer 4"""
        return self._create_ct(4)

    @property
    def ct5(self) -> CT:
        """Current transformer 5"""
        return self._create_ct(5)

    @property
    def ct6(self) -> CT:
        """Current transformer 6"""
        return self._create_ct(6)

    @property
    def command_status(self) -> str | None:
        """What became of the last command: Sending, Done or Failed

        There is one status per device. Until a new command is on its way, it is
        still about the previous one. None if there was no command, or it is unknown.
        """
        if self._int("cmt") == NO_COMMAND:
            return None
        return self._name_of("cmt", COMMAND_STATUS)

    @property
    def priority(self) -> int | None:
        """Priority among the devices that take surplus power"""
        return self._int("pri")

    @property
    def supply_frequency(self) -> float | None:
        """Supply frequency in Hz"""
        return self._float("frq")

    @property
    def supply_voltage(self) -> float | None:
        """Supply voltage in V"""
        return scaled(self._float("vol"), 10)

    @property
    def power_grid(self) -> int | None:
        """Grid power in W"""
        return self._int("grd")

    @property
    def power_generated(self) -> int | None:
        """Generated power in W"""
        return self._int("gen")

    @property
    def energy_total(self) -> float | None:
        """Device total energy from history data"""
        return self.history_data.get("device_total")

    @property
    def energy_green(self) -> float | None:
        """Device green energy from history data"""
        return self.history_data.get("device_green")

    def _show_energy(self) -> str:
        """The energy lines of show(), only for history that was read"""
        return "".join(
            f"Energy {key} {self.history_data[key]}kWh\n"
            for key in self.ct_keys
            if self.history_data.get(key) is not None
        )

    async def set_priority(self, priority: int) -> bool:
        """Set device priority"""
        priority = not_negative(priority, "Priority")
        await self._send_command(
            f"/cgi-set-priority-{self.prefix}{self._serialno}-{priority}"
        )
        self._data["pri"] = priority
        return True
