import logging
from abc import ABC
from abc import abstractmethod
from collections.abc import Hashable
from datetime import UTC
from datetime import datetime
from datetime import timedelta

from pymyenergi.connection import Connection
from pymyenergi.exceptions import MyenergiException
from pymyenergi.exceptions import unexpected_response

from . import HOUR
from . import MINUTE

_LOGGER = logging.getLogger(__name__)

ISSUES_URL = "https://github.com/CJNE/pymyenergi/issues"

# A device may miss a reply; after this long its old values are not used
MISSING_DEVICE_GRACE = timedelta(minutes=5)


class CT:
    """Current Transformer class"""

    def __init__(self, name, value=0, phase=None) -> None:
        self._name = name
        self._value = value
        self._phase = phase

    @property
    def name(self):
        """Name of CT clamp"""
        return self._name

    @property
    def name_as_key(self):
        """Snake case version of name"""
        return "ct_" + self._name.replace(" ", "_").lower()

    @property
    def power(self):
        """Power reading of CT clamp in W, None if it was not sent"""
        return self._value

    @property
    def phase(self):
        """What phase the CT is assigned to"""
        return self._phase

    @property
    def is_assigned(self):
        """Is the CT assigned?"""
        return self.name != "None"

    @property
    def is_generation(self):
        return "generation" in self._name.lower()

    @property
    def is_grid(self):
        return "grid" in self._name.lower()


def name_at(names, code):
    """The name for a status code from the API, or None if the code is unknown."""
    if not isinstance(code, int):
        # Missing (None) or not a number
        return None
    if code < 0 or code >= len(names):
        # Outside the known list
        return None
    return names[code]


def add_power(total, power):
    """Add a power reading to a total. A missing one (None) does not count as 0."""
    if power is None:
        return total
    if total is None:
        return power
    return total + power


def scaled(value, divisor):
    """A number from the API in its normal unit, None if it was not sent."""
    if value is None:
        return None
    return value / divisor


class BaseDevice(ABC):
    """Base class for myenergi devices"""

    _ct_count = 3
    # From when the energy in history_data counts, None until it has been read
    history_start = None

    def __init__(self, connection: Connection, serialno, data=None) -> None:
        self._connection = connection
        self._serialno = serialno
        self._data = data or {}
        self._name = None
        self._warned_values = set()
        # Set while the hub's replies leave this device out: its data is old
        self.missing_since = None
        self.is_vhub_enabled = self._data.get("isVHubEnabled", False)
        self.ct_groups = {}
        self.refresh_ct_groups()

    def _name_of(self, key, names, default=None):
        """The name in `names` (list or dict) for the value the API sends in `key`.

        `default` is used when the API leaves the key out. A value without a
        name is logged as a warning.
        """
        value = self._data.get(key, default)
        if isinstance(names, list):
            name = name_at(names, value)
        else:
            name = names.get(value) if isinstance(value, Hashable) else None
        # "Unkn0" and "Unkn2" in the status lists are placeholders, not names
        if value not in (None, "") and (name is None or name.startswith("Unkn")):
            self._warn_unknown_value(key, value)
        return name

    def _warn_unknown_value(self, key, value):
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
    def is_gone(self):
        """Whether it has been missing from the replies too long to use its values"""
        if self.missing_since is None:
            return False
        return datetime.now(UTC) - self.missing_since >= MISSING_DEVICE_GRACE

    @property
    @abstractmethod
    def kind(self):
        """What kind of device"""

    @property
    @abstractmethod
    def prefix(self):
        """Device prefix used in api calls"""

    def _create_ct(self, ct_number):
        """Create a CT from data"""
        return CT(
            self._data.get(f"ectt{ct_number}", "None"),
            self._data.get(f"ectp{ct_number}"),
            self._data.get(f"ect{ct_number}p", None),
        )

    async def _send_command(self, url):
        """Send a command to the hub; raise if it refuses. Returns the reply."""
        reply = await self._connection.get(url)
        status = reply.get("status", 0) if isinstance(reply, dict) else 0
        _LOGGER.debug("Command reply status: %s", status)
        # A refusal is HTTP 200 with a status other than 0
        if str(status) != "0":
            raise MyenergiException(f"COMMAND_REFUSED_{status}")
        return reply

    async def fetch_data(self):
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

    async def app_settings(self):
        """The device's settings as the app reads them. Needs the app login.

        May hold PIN codes: never log it.
        """
        return await self._connection.trpc_get(
            "device.userDeviceSettings.getSettings",
            {"deviceSerialNo": str(self._serialno)},
        )

    async def energy_today(self, raw_response=False):
        today = datetime.now(UTC)
        today = today.replace(hour=0, minute=0, second=0, microsecond=0)
        # return await self.history_energy_minutes(today, 1440)
        return await self.history_energy_hours(today, 24, raw_response)

    async def history_energy_minutes(
        self, date_from, how_long=1440, raw_response=False
    ):
        if date_from is None:
            date_from = datetime.now(UTC) - timedelta(minutes=how_long)
        return await self.fetch_history_data(date_from, how_long, MINUTE, raw_response)

    async def history_energy_hours(self, date_from, how_long=24, raw_response=False):
        if date_from is None:
            date_from = datetime.now(UTC) - timedelta(hours=how_long)
        return await self.fetch_history_data(date_from, how_long, HOUR, raw_response)

    async def fetch_history_data(
        self, date_from, how_long, resolution, raw_response=False
    ):
        energy_wh = {
            "gep": 0,
            "gen": 0,
            "imp": 0,
            "exp": 0,
            "h1d": 0,
            "h1b": 0,
            "h2d": 0,
            "h2b": 0,
            "h3d": 0,
            "h3b": 0,
            "ct1": 0,
            "ct2": 0,
            "ct3": 0,
            "ct4": 0,
            "ct5": 0,
            "ct6": 0,
            "ive1": 0,
            "ivi1": 0,
            "bdp1": 0,
            "bcp1": 0,
            "pvp1": 0,
        }
        if resolution == MINUTE:
            url = f"/cgi-jday-{self.prefix}{self._serialno}-{date_from.year}-{date_from.month}-{date_from.day}-{date_from.hour}-0-{how_long}"
        else:
            url = f"/cgi-jdayhour-{self.prefix}{self._serialno}-{date_from.year}-{date_from.month}-{date_from.day}-{date_from.hour}-{how_long}"
        _LOGGER.debug(f"Fetching {resolution} history data for {self.kind}")
        response = await self._connection.get(url)
        data = (
            response.get(f"U{self.serial_number}")
            if isinstance(response, dict)
            else None
        )
        if not isinstance(data, list):
            raise unexpected_response(url, response)
        if raw_response:
            return data

        try:
            for row in data:
                for key in energy_wh:
                    if key in ["ct1", "ct2", "ct3", "ct4", "ct5", "ct6"]:
                        watt_hours = (
                            row.get(f"pe{key}", 0) / 3600
                            - row.get(f"ne{key}", 0) / 3600
                        )
                    else:
                        watt_hours = row.get(key, 0) / 3600
                    energy_wh[key] = energy_wh[key] + watt_hours
        except (AttributeError, TypeError) as err:
            # A row that is not an object, or a value that is not a number
            raise unexpected_response(url, response) from err

        device_boosted = round(
            (energy_wh["h1b"] + energy_wh["h2b"] + energy_wh["h3b"]) / 1000, 2
        )
        device_green = round(
            (energy_wh["h1d"] + energy_wh["h2d"] + energy_wh["h3d"]) / 1000, 2
        )

        return_data = {
            "generated": round(energy_wh["gep"] / 1000, 2),
            "grid_import": round(energy_wh["imp"] / 1000, 2),
            "grid_export": round(energy_wh["exp"] / 1000, 2),
            "battery_charge": round(energy_wh["bcp1"] / 1000, 2),
            "battery_discharge": round(energy_wh["bdp1"] / 1000, 2),
            "inverter_export": round(energy_wh["ive1"] / 1000, 2),
            "inverter_import": round(energy_wh["ivi1"] / 1000, 2),
            "device_boosted": device_boosted,
            "device_green": device_green,
            "device_total": device_boosted + device_green,
        }
        if resolution == MINUTE:
            return_data["pv_total"] = round(energy_wh["pvp1"] / 1000, 2)

        for i in range(6):
            key = f"ct{i + 1}"
            if hasattr(self, key):
                ct_key = getattr(self, key).name_as_key
                if ct_key != "ct_none":
                    return_data[ct_key] = round(
                        (return_data.get(ct_key, 0) + (energy_wh[f"ct{i + 1}"] / 1000)),
                        2,
                    )
        return return_data

    @property
    def name(self):
        """Name of device"""
        return self._name

    @name.setter
    def name(self, value):
        self._name = value

    @property
    def serial_number(self):
        """Serial Number"""
        return self._data.get("sno", None)

    @property
    def firmware_version(self):
        """Firmware version"""
        return self._data.get("fwv", None)

    @property
    def date(self):
        """Device date"""
        return self._data.get("dat")

    @property
    def time(self):
        """Device time"""
        return self._data.get("tim")

    @property
    def ct1(self):
        """Current transformer 1"""
        return self._create_ct(1)

    @property
    def ct2(self):
        """Current transformer 2"""
        return self._create_ct(2)

    @property
    def ct3(self):
        """Current transformer 3"""
        return self._create_ct(3)

    @property
    def ct_keys(self):
        """Return CT key names that are not none"""
        keys = {}
        for i in range(self._ct_count):
            ct = getattr(self, f"ct{i + 1}")
            if ct.name_as_key == "ct_none":
                continue
            keys[ct.name_as_key] = keys.get(ct.name_as_key, 0) + 1
        return keys

    @property
    def data(self):
        """All device data"""
        return self._data

    def refresh_ct_groups(self):
        groups = {}
        for i in range(6):
            key = f"ct{i + 1}"
            if hasattr(self, key):
                ct = getattr(self, key)
                if ct.name_as_key != "ct_none":
                    groups[ct.name_as_key] = add_power(
                        groups.get(ct.name_as_key), ct.power
                    )
        self.ct_groups = groups

    @data.setter
    def data(self, value):
        """Set all device data"""
        # Forget warned values that are gone, to warn again when they come back.
        # The old data counts too: a command may have replaced the value there.
        self._warned_values = {
            (key, seen)
            for key, seen in self._warned_values
            if repr(self._data.get(key)) == seen and repr(value.get(key)) == seen
        }
        self._data = value
        self.is_vhub_enabled = value.get("isVHubEnabled", False)
        self.refresh_ct_groups()

    async def refresh_history_data(self, from_date, how_long, resolution):
        """Refresh device history data"""
        self.history_data = await self.fetch_history_data(
            from_date, how_long, resolution
        )
        self.history_start = from_date

    async def refresh(self):
        """Refresh device data"""
        self.data = await self.fetch_data()

    def __str__(self):
        return f"{self.kind} S/N: {self._serialno}"

    def __repr__(self):
        return f"{self.kind}-{self._serialno}"


class SixClampsMixin:
    """CT4 to CT6, for the Zappi, Eddi+ and Libbi."""

    _ct_count = 6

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


class MeteredDeviceMixin:
    """Readings, energy history and priority of the Zappi, Eddi and Libbi.

    The Harvi only has clamps, so it does not use this.
    """

    @property
    def supply_frequency(self):
        """Supply frequency in Hz"""
        return self._data.get("frq")

    @property
    def supply_voltage(self):
        """Supply voltage in V"""
        return scaled(self._data.get("vol"), 10)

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

    def _show_energy(self):
        """The energy lines of show(), only for history that was read"""
        return "".join(
            f"Energy {key} {self.history_data[key]}kWh\n"
            for key in self.ct_keys
            if key in self.history_data
        )

    async def set_priority(self, priority):
        """Set device priority"""
        await self._send_command(
            f"/cgi-set-priority-{self.prefix}{self._serialno}-{int(priority)}"
        )
        self._data["pri"] = int(priority)
        return True
