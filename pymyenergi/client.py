import logging
from datetime import UTC
from datetime import datetime
from datetime import timedelta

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
from .base_device import add_power
from .eddi import Eddi
from .harvi import Harvi
from .hub import Hub
from .libbi import Libbi
from .zappi import Zappi

_LOGGER = logging.getLogger(__name__)

# A device may miss a reply; after this long its old values are left out of totals
MISSING_DEVICE_GRACE = timedelta(minutes=5)


def device_factory(conn, kind, serial, data=None):
    """Create device instances"""
    if kind == ZAPPI:
        return Zappi(conn, serial, data)
    if kind == EDDI:
        return Eddi(conn, serial, data)
    if kind == HARVI:
        return Harvi(conn, serial, data)
    if kind == LIBBI:
        return Libbi(conn, serial, data)
    raise Exception(f"Unsupported device type {kind}")


class MyenergiClient:
    """Zappi Client for myenergi API."""

    def __init__(
        self,
        connection: Connection,
    ) -> None:
        self._connection = connection
        self.hub = Hub(connection)
        self.devices = {}
        self._data = []
        self._keys = None
        self._totals = {}
        self._history_totals = {}
        self._firmware_version = ""

    @property
    def site_name(self):
        """myenergi API site name"""
        return self.find_device_name("siteName", f"Hub_{self._connection.username}")

    @property
    def serial_number(self):
        """Hub serial number"""
        return self._connection.username

    @property
    def firmware_version(self):
        """Hub firmware version"""
        return self._firmware_version

    def _present_devices(self):
        """The devices with values recent enough to use in totals."""
        gone_before = datetime.now(UTC) - MISSING_DEVICE_GRACE
        return [
            device
            for device in self.get_devices_sync()
            if device.missing_since is None or device.missing_since > gone_before
        ]

    def _calculate_history_totals(self):
        """Calculate history data totals"""
        devices = self._present_devices()
        energy_keys = ["generated", "grid_import", "grid_export"]
        self._history_totals = {}
        zappi_or_eddi_or_libbi = None
        for device in devices:
            if device.is_vhub_enabled:
                zappi_or_eddi_or_libbi = device
                break
        if zappi_or_eddi_or_libbi is None:
            for device in devices:
                if device.kind == ZAPPI or device.kind == EDDI or device.kind == LIBBI:
                    zappi_or_eddi_or_libbi = device
                    break
        if zappi_or_eddi_or_libbi is not None:
            history = zappi_or_eddi_or_libbi.history_data
            for key in energy_keys:
                self._history_totals[key] = history.get(key)
            self._history_totals["green"] = history.get("device_green")

    def _calculate_totals(self):
        """Calculate current data totals"""
        devices = self._present_devices()
        self._totals = {}
        zappi_or_eddi_or_libbi = None
        self._totals[CT_GRID] = None
        self._totals[CT_GENERATION] = None
        for device in devices:
            # Every device has CT1 to CT3
            clamps = [device.ct1, device.ct2, device.ct3]
            if device.kind in [ZAPPI, EDDI, LIBBI]:
                clamps += [device.ct4, device.ct5, device.ct6]
            for clamp in clamps:
                if clamp.is_assigned:
                    self._totals[clamp.name] = add_power(
                        self._totals.get(clamp.name), clamp.power
                    )
            if device.kind in [ZAPPI, EDDI, LIBBI]:
                zappi_or_eddi_or_libbi = device

        if zappi_or_eddi_or_libbi is not None:
            self._totals[FREQUENCY_GRID] = zappi_or_eddi_or_libbi.supply_frequency
            self._totals[VOLTAGE_GRID] = zappi_or_eddi_or_libbi.supply_voltage
        # Pass on the device's own grid (grd) and generation (gen) values, as the
        # myenergi app shows them. Summing CTs can miss a phase when the API leaves
        # one CT out (ectt6 "None"). Keep the CT sum only when the device sends none.
        if zappi_or_eddi_or_libbi is not None:
            if zappi_or_eddi_or_libbi.power_grid is not None:
                self._totals[CT_GRID] = zappi_or_eddi_or_libbi.power_grid
            if zappi_or_eddi_or_libbi.power_generated is not None:
                self._totals[CT_GENERATION] = zappi_or_eddi_or_libbi.power_generated

    def get_power_totals(self):
        return self._totals

    @property
    def consumption_home(self):
        """Calculates home power, None without a grid power reading"""
        # calculation is all generation + grid + battery - device consumption
        if self.power_grid is None:
            return None
        return (
            self.power_grid
            + (self.power_generation or 0)
            + (self.power_battery or 0)
            - (self.power_charging or 0)
        )

    @property
    def energy_imported(self):
        """Grid imported energy"""
        return self._history_totals.get("grid_import")

    @property
    def energy_exported(self):
        """Grid exported energy"""
        return self._history_totals.get("grid_export")

    @property
    def energy_generated(self):
        """Generated energy"""
        return self._history_totals.get("generated")

    @property
    def energy_green(self):
        """Green energy"""
        return self._history_totals.get("green")

    @property
    def power_grid(self):
        """Grid total power"""
        return self._totals.get(CT_GRID)

    @property
    def frequency_grid(self):
        """Grid frequency"""
        return self._totals.get(FREQUENCY_GRID)

    @property
    def voltage_grid(self):
        """Grid frequency"""
        return self._totals.get(VOLTAGE_GRID)

    @property
    def power_generation(self):
        """Generation total power"""
        return self._totals.get(CT_GENERATION)

    @property
    def power_charging(self):
        """Chargers total power"""
        return self._totals.get(CT_LOAD)

    @property
    def power_battery(self):
        """Battery total power"""
        return self._totals.get(CT_BATTERY)

    def find_device_name(self, key, default_value):
        """Find device or site name"""
        keys = next(iter(self._keys.values()), [])
        for item in keys:
            if isinstance(item, dict) and item.get("key") == key:
                return item.get("val") or default_value
        return default_value

    async def refresh(self):
        """Refresh device data"""
        _LOGGER.debug("Refreshing data for all myenergi devices")
        data = await self.fetch_data()
        self._data = data["devices"]
        self._keys = data["keys"]
        # All at once, so they are numbered as in ha-myenergi diagnostics
        register_serials(
            device["sno"]
            for grp in self._data
            for key, devices in grp.items()
            if key in DEVICE_TYPES
            for device in devices
            if "sno" in device
        )
        seen = set()
        for grp in self._data:
            if not grp:
                continue
            keys = list(grp.keys())
            key = keys[0]
            if len(keys) > 1 and keys[1] == "fwv":
                self._firmware_version = grp["fwv"]
            if key not in DEVICE_TYPES:
                if key == "fwv":
                    self._firmware_version = grp[key]
                else:
                    _LOGGER.debug(f"Unknown device type: {key}")
                continue
            devices = grp[key]
            for device_data in devices:
                serial = device_data.get("sno")
                seen.add(serial)
                existing_device = self.devices.get(serial, None)
                if existing_device is None:
                    existing_device = device_factory(
                        self._connection, key, serial, device_data
                    )
                    serial_key = existing_device.prefix + str(
                        existing_device.serial_number
                    )
                    existing_device.name = self.find_device_name(
                        serial_key,
                        f"{existing_device.kind}-{existing_device.serial_number}",
                    )
                    _LOGGER.debug(
                        f"Adding {existing_device.kind} {mask_serial(serial)} "
                        f"(fwv {existing_device.firmware_version})"
                    )
                    self.devices[serial] = existing_device
                else:
                    _LOGGER.debug(
                        f"Updating {existing_device.kind} {mask_serial(serial)}"
                    )
                    existing_device.data = device_data

                # Update the extra information available on libbi
                # this is the bit that requires OAuth
                if existing_device.kind in (LIBBI, ZAPPI):
                    await existing_device.refresh_extra()
        self._mark_missing(seen)
        self._calculate_totals()

    def _mark_missing(self, seen):
        """Note since when a device is left out, logging each change once."""
        for serial, device in self.devices.items():
            if serial in seen:
                if device.missing_since is not None:
                    _LOGGER.info(
                        f"{device.kind} {mask_serial(serial)} is back in the myenergi reply"
                    )
                    device.missing_since = None
            elif device.missing_since is None:
                _LOGGER.info(
                    f"{device.kind} {mask_serial(serial)} is missing from the myenergi reply"
                )
                device.missing_since = datetime.now(UTC)

    async def refresh_history_today(self):
        today = datetime.now(UTC)
        today = today.replace(hour=0, minute=0, second=0, microsecond=0)
        return await self.refresh_history(today, 24, HOUR)

    async def refresh_history(self, from_date, how_long, resolution):
        """Refresh history data for eddi and zappi"""
        await self.get_devices("all", False)
        first_error = None
        for device in self._present_devices():
            if device.kind == HARVI:
                continue
            try:
                await device.refresh_history_data(from_date, how_long, resolution)
            except (TimeoutException, WrongCredentials):
                # The other devices would fail the same way
                raise
            except MyenergiException as err:
                first_error = first_error or err
        self._calculate_history_totals()
        if first_error is not None:
            raise first_error

    async def fetch_data(self):
        """Fetch data from myenergi"""
        keys = self._keys
        if keys is None:
            url = "/cgi-get-app-key-"
            keys = await self._connection.get(url)
            if not isinstance(keys, dict) or not all(
                isinstance(v, list) for v in keys.values()
            ):
                raise unexpected_response(url, keys)
        url = "/cgi-jstatus-*"
        devices = await self._connection.get(url)
        if not isinstance(devices, list) or not all(
            isinstance(grp, dict) for grp in devices
        ):
            raise unexpected_response(url, devices)
        data = {"devices": devices, "keys": keys}
        return data

    async def get_devices(self, kind="all", refresh=True):
        """Fetch devices, all or of a specific kind"""
        if refresh or not self.devices:
            await self.refresh()
        return self.get_devices_sync(kind)

    def get_devices_sync(self, kind="all"):
        """Return current devices"""
        all_devices = list(self.devices.values())
        if kind == "all":
            return all_devices
        return list(filter(lambda d: d.kind == kind, all_devices))

    async def show(self):
        out = ""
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
            if device.kind != HARVI and device.energy_total is not None:
                out = out + f"\t{device.energy_total}kWh today\n"
                for key in device.ct_keys:
                    if key in device.history_data:
                        out = out + f"\t{key} {device.history_data[key]}kWh today\n"
                out = out + "\n"
            else:
                out = out + "\n\n"
        return out
