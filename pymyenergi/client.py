import logging
from datetime import UTC
from datetime import datetime
from typing import Any

from pymyenergi.connection import Connection
from pymyenergi.exceptions import MyenergiException
from pymyenergi.exceptions import TimeoutException
from pymyenergi.exceptions import WrongCredentials
from pymyenergi.exceptions import mask_serial
from pymyenergi.exceptions import register_serials
from pymyenergi.exceptions import unexpected_response

from . import CT_BATTERY
from . import CT_GENERATION
from . import CT_GRID
from . import CT_LOAD
from . import DEVICE_TYPES
from . import EDDI
from . import FREQUENCY_GRID
from . import HARVI
from . import HOUR
from . import LIBBI
from . import VOLTAGE_GRID
from . import ZAPPI
from .base_device import BaseDevice
from .base_device import MeteredDevice
from .base_device import add_power
from .eddi import Eddi
from .export_margin import AppRead
from .export_margin import ExportMarginMixin
from .harvi import Harvi
from .hub import Hub
from .libbi import Libbi
from .values import as_str
from .zappi import Zappi

_LOGGER = logging.getLogger(__name__)


def device_factory(
    conn: Connection, kind: str, serial: int | str, data: dict[str, Any] | None = None
) -> BaseDevice:
    """Create device instances"""
    if kind == ZAPPI:
        return Zappi(conn, serial, data)
    if kind == EDDI:
        return Eddi(conn, serial, data)
    if kind == HARVI:
        return Harvi(conn, serial, data)
    if kind == LIBBI:
        return Libbi(conn, serial, data)
    raise ValueError(f"Unsupported device type {kind}")


def _is_device_group(group: Any) -> bool:
    """Whether a part of the status reply holds a list of objects per device kind"""
    if not isinstance(group, dict):
        return False
    for kind in DEVICE_TYPES:
        devices = group.get(kind, [])
        if not isinstance(devices, list):
            return False
        if not all(isinstance(device, dict) for device in devices):
            return False
    return True


class MyenergiClient:
    """All devices of a myenergi hub, and the totals of the site."""

    def __init__(
        self,
        connection: Connection,
        read_export_margin: bool = True,
        read_app_settings: bool = True,
    ) -> None:
        """`read_export_margin=False` saves an app request per Zappi and Libbi.

        A refresh waits for the app settings, so a slow app server delays every
        device. With `read_app_settings=False` it leaves them out, and the caller
        reads them with `refresh_app_settings()`.
        """
        self._connection = connection
        self._read_export_margin = read_export_margin
        self._read_app_settings = read_app_settings
        self._location_read = AppRead("location of the account")
        self.hub = Hub(connection)
        self.devices: dict[int, BaseDevice] = {}
        self._data: list[dict[str, Any]] = []
        self._keys: dict[str, list[Any]] | None = None
        self._totals: dict[str, Any] = {}
        self._history_totals: dict[str, float | None] = {}
        self._firmware_version = ""
        self._warned_no_serial = False

    @property
    def site_name(self) -> str:
        """myenergi API site name"""
        return self.find_device_name("siteName", f"Hub_{self._connection.username}")

    @property
    def serial_number(self) -> str | None:
        """Hub serial number"""
        return self._connection.username

    @property
    def firmware_version(self) -> str:
        """Hub firmware version"""
        return self._firmware_version

    def _present_devices(self) -> list[BaseDevice]:
        """The devices with values recent enough to use in totals."""
        return [device for device in self.get_devices_sync() if not device.is_gone]

    def _calculate_history_totals(self, from_date: datetime) -> None:
        """Take the site's energy from one device: each one reports the whole site.

        A source whose history does not start at `from_date` (it could not be read
        on a new day) gives no totals. Another device is not used instead: its
        green energy differs, and switching back would count energy twice.
        """
        devices = [d for d in self._present_devices() if isinstance(d, MeteredDevice)]
        self._history_totals = {}
        if not devices:
            return
        # The device that acts as the hub, otherwise the first one
        source = next((d for d in devices if d.is_vhub_enabled), devices[0])
        if source.history_start != from_date:
            return
        for key in ("generated", "grid_import", "grid_export"):
            self._history_totals[key] = source.history_data.get(key)
        self._history_totals["green"] = source.history_data.get("device_green")

    def _calculate_totals(self) -> None:
        """Calculate current data totals"""
        self._totals = {CT_GRID: None, CT_GENERATION: None}
        for device in self._present_devices():
            for clamp in device.clamps:
                if clamp.is_assigned:
                    self._totals[clamp.name] = add_power(
                        self._totals.get(clamp.name), clamp.power
                    )
        devices = [d for d in self._present_devices() if isinstance(d, MeteredDevice)]
        if not devices:
            return
        # The values of a device that missed a reply are old, so others go first
        up_to_date = [d for d in devices if d.missing_since is None]
        source = (up_to_date or devices)[-1]

        self._totals[FREQUENCY_GRID] = source.supply_frequency
        self._totals[VOLTAGE_GRID] = source.supply_voltage
        # Pass on the device's own grid (grd) and generation (gen) values, as the
        # myenergi app shows them. Summing CTs can miss a phase when the API leaves
        # one CT out (ectt6 "None"). Keep the CT sum only when the device sends none.
        if source.power_grid is not None:
            self._totals[CT_GRID] = source.power_grid
        if source.power_generated is not None:
            self._totals[CT_GENERATION] = source.power_generated

    def get_power_totals(self) -> dict[str, Any]:
        """Power per kind of clamp in W, and the grid voltage and frequency"""
        return self._totals

    @property
    def consumption_home(self) -> int | None:
        """Home power: grid + generation + battery - charging, None without grid power"""
        if self.power_grid is None:
            return None
        return (
            self.power_grid
            + (self.power_generation or 0)
            + (self.power_battery or 0)
            - (self.power_charging or 0)
        )

    @property
    def energy_imported(self) -> float | None:
        """Grid imported energy"""
        return self._history_totals.get("grid_import")

    @property
    def energy_exported(self) -> float | None:
        """Grid exported energy"""
        return self._history_totals.get("grid_export")

    @property
    def energy_generated(self) -> float | None:
        """Generated energy"""
        return self._history_totals.get("generated")

    @property
    def energy_green(self) -> float | None:
        """Green energy"""
        return self._history_totals.get("green")

    @property
    def power_grid(self) -> int | None:
        """Grid total power"""
        return self._totals.get(CT_GRID)

    @property
    def frequency_grid(self) -> float | None:
        """Grid frequency"""
        return self._totals.get(FREQUENCY_GRID)

    @property
    def voltage_grid(self) -> float | None:
        """Grid voltage"""
        return self._totals.get(VOLTAGE_GRID)

    @property
    def power_generation(self) -> int | None:
        """Generation total power"""
        return self._totals.get(CT_GENERATION)

    @property
    def power_charging(self) -> int | None:
        """Chargers total power"""
        return self._totals.get(CT_LOAD)

    @property
    def power_battery(self) -> int | None:
        """Battery total power"""
        return self._totals.get(CT_BATTERY)

    def find_device_name(self, key: str, default_value: str) -> str:
        """Find device or site name"""
        keys = next(iter((self._keys or {}).values()), [])
        for item in keys:
            if isinstance(item, dict) and item.get("key") == key:
                return as_str(item.get("val")) or default_value
        return default_value

    async def refresh(self) -> None:
        """Refresh device data"""
        _LOGGER.debug("Refreshing data for all myenergi devices")
        data = await self.fetch_data()
        self._data = data["devices"]
        self._keys = data["keys"]
        # All at once, so they are numbered as in ha-myenergi diagnostics
        serials = {
            device["sno"]
            for grp in self._data
            for key, devices in grp.items()
            if key in DEVICE_TYPES
            for device in devices
            if device.get("sno") is not None
        }
        register_serials(serials)
        if self.devices and not serials <= self.devices.keys():
            await self._refresh_names()
        seen = set()
        for grp in self._data:
            self._firmware_version = as_str(grp.get("fwv")) or self._firmware_version
            for kind, devices in grp.items():
                if kind in DEVICE_TYPES:
                    for device_data in devices:
                        if device_data.get("sno") is None:
                            self._warn_no_serial(kind)
                            continue
                        seen.add(device_data["sno"])
                        await self._update_device(kind, device_data)
                elif isinstance(devices, list):
                    # The hub also sends plain values, such as its firmware version
                    _LOGGER.debug("Unknown device type: %s", kind)
        self._mark_missing(seen)
        self._calculate_totals()

    async def _refresh_names(self) -> None:
        """Read the names again, which are older than a device that was just added."""
        try:
            self._keys = await self._fetch_keys()
        except MyenergiException as err:
            _LOGGER.debug("Could not read the device names: %s", err)

    def _warn_no_serial(self, kind: str) -> None:
        """Warn once about a device that cannot be told apart from others."""
        if not self._warned_no_serial:
            self._warned_no_serial = True
            _LOGGER.warning("Left out a %s without a serial number", kind)

    async def _update_device(self, kind: str, device_data: dict[str, Any]) -> None:
        """Put new data in a device; a serial seen for the first time gets a new one"""
        serial: Any = device_data.get("sno")
        device = self.devices.get(serial)
        if device is None:
            device = device_factory(self._connection, kind, serial, device_data)
            device.name = self.find_device_name(
                f"{device.prefix}{serial}", f"{kind}-{serial}"
            )
            if isinstance(device, ExportMarginMixin):
                device.reads_export_margin = self._read_export_margin
            self.devices[serial] = device
            _LOGGER.debug(
                "Adding %s %s (fwv %s)",
                kind,
                mask_serial(serial),
                device.firmware_version,
            )
        else:
            _LOGGER.debug("Updating %s %s", kind, mask_serial(serial))
            device.data = device_data

        if self._read_app_settings:
            await device.refresh_extra()

    async def refresh_app_settings(self) -> None:
        """Read the settings that only the app has, of every device.

        Each kind is asked for at most once every 5 minutes, so this can follow
        every refresh. A failure is logged, and leaves the settings as they were.
        """
        if not self._connection.has_app_login:
            return
        await self._location_read.run(self._connection.find_location)
        for device in self._present_devices():
            await device.refresh_extra()

    def _mark_missing(self, seen: set[int]) -> None:
        """Note since when a device is left out, logging each change once."""
        for serial, device in self.devices.items():
            if serial in seen:
                if device.missing_since is not None:
                    _LOGGER.info(
                        "%s %s is back in the myenergi reply",
                        device.kind,
                        mask_serial(serial),
                    )
                    device.missing_since = None
            elif device.missing_since is None:
                _LOGGER.info(
                    "%s %s is missing from the myenergi reply",
                    device.kind,
                    mask_serial(serial),
                )
                device.missing_since = datetime.now(UTC)

    async def refresh_history_today(self) -> None:
        """Refresh the energy since midnight UTC"""
        today = datetime.now(UTC)
        today = today.replace(hour=0, minute=0, second=0, microsecond=0)
        return await self.refresh_history(today, 24, HOUR)

    async def refresh_history(
        self, from_date: datetime, how_long: int, resolution: str
    ) -> None:
        """Refresh the energy history of every device but the Harvi, which has none.

        One failing device does not stop the others: its error is raised at the end.
        """
        await self.get_devices("all", False)
        first_error = None
        try:
            for device in self._present_devices():
                if not isinstance(device, MeteredDevice):
                    continue
                try:
                    await device.refresh_history_data(from_date, how_long, resolution)
                except (TimeoutException, WrongCredentials):
                    # The other devices would fail the same way
                    raise
                except MyenergiException as err:
                    first_error = first_error or err
        finally:
            self._calculate_history_totals(from_date)
        if first_error is not None:
            raise first_error

    async def _fetch_keys(self) -> dict[str, list[Any]]:
        """Read the names of the site and the devices"""
        url = "/cgi-get-app-key-"
        keys = await self._connection.get(url)
        if not isinstance(keys, dict) or not all(
            isinstance(v, list) for v in keys.values()
        ):
            raise unexpected_response(url, keys)
        return keys

    async def fetch_data(self) -> dict[str, Any]:
        """Fetch data from myenergi"""
        keys = self._keys
        if keys is None:
            keys = await self._fetch_keys()
        url = "/cgi-jstatus-*"
        devices = await self._connection.get(url)
        if not isinstance(devices, list) or not all(map(_is_device_group, devices)):
            raise unexpected_response(url, devices)
        return {"devices": devices, "keys": keys}

    async def get_devices(
        self, kind: str = "all", refresh: bool = True
    ) -> list[BaseDevice]:
        """Fetch devices, all or of a specific kind"""
        if refresh or not self.devices:
            await self.refresh()
        return self.get_devices_sync(kind)

    def get_devices_sync(self, kind: str = "all") -> list[BaseDevice]:
        """Return current devices"""
        return [d for d in self.devices.values() if kind in ("all", d.kind)]

    async def show(self) -> str:
        """Refresh everything and return an overview of the site as text"""
        devices = await self.get_devices()
        await self.refresh_history_today()
        out = f"Site name: {self.site_name}\n"
        out = out + f"Home consumption             : {self.consumption_home}W\n"
        out = out + f"Power grid                   : {self.power_grid}W\n"
        out = out + f"Power generation             : {self.power_generation}W\n"
        out = out + f"Power EV charge              : {self.power_charging}W\n"
        out = out + f"Power battery                : {self.power_battery}W\n"
        out = out + f"Grid voltage                 : {self.voltage_grid}V\n"
        out = out + f"Grid frequency               : {self.frequency_grid}Hz\n"
        out = out + "\nToday\n"
        out = out + f"Energy imported              : {self.energy_imported}kWh\n"
        out = out + f"Energy exported              : {self.energy_exported}kWh\n"
        out = out + f"Energy generated             : {self.energy_generated}kWh\n"
        out = out + f"Energy green                 : {self.energy_green}kWh\n"
        out = out + "\n"
        out = out + f"Hub serial number            : {self.serial_number}\n"
        out = out + f"Hub firmware version         : {self.firmware_version}\n"
        out = out + "Devices:\n"
        for device in devices:
            out = out + f"\t{device.kind.capitalize()}: {device.name}"
            if device.is_vhub_enabled:
                out = out + " (vhub)"
            if isinstance(device, MeteredDevice) and device.energy_total is not None:
                out = out + f"\t{device.energy_total}kWh today\n"
                for key in device.ct_keys:
                    if device.history_data.get(key) is not None:
                        out = out + f"\t{key} {device.history_data[key]}kWh today\n"
                out = out + "\n"
            else:
                out = out + "\n\n"
        return out
