import json
import logging

from pymyenergi.connection import Connection

from . import LIBBI
from .base_device import BaseDevice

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


class Libbi(BaseDevice):
    """Libbi Client for myenergi API."""

    def __init__(self, connection: Connection, serialno, data=None) -> None:
        self.history_data = {}
        self._extra_data = {}
        super().__init__(connection, serialno, data)

    async def refresh_extra(self):
        # only refresh this data if we have app credentials
        if self._connection.app_email and self._connection.app_password:
            # check if charge from grid is enabled
            chargeFromGrid = await self._connection.get(
                "/api/AccountAccess/LibbiMode?serialNo=" + str(self.serial_number),
                oauth=True,
            )
            self._extra_data["charge_from_grid"] = chargeFromGrid["content"][
                str(self.serial_number)
            ]

            # check the target for grid charging
            chargeTarget = await self._connection.get(
                "/api/AccountAccess/" + str(self.serial_number) + "/LibbiChargeSetup",
                oauth=True,
            )
            self._extra_data["charge_target"] = chargeTarget["content"]["energyTarget"]

            # The tariff needs the hub id (Connection.discoverHubs); without it
            # skip the tariff, so callers that never looked it up are unaffected
            if getattr(self._connection, "hub_id", ""):
                # grab the energy provider
                energyProvider = await self._connection.get(
                    "/api/AccountAccess/Hubs/EnergyProvider?hubId="
                    + str(self._connection.hub_id),
                    oauth=True,
                )
                self._extra_data["energy_provider"] = energyProvider["content"]

                # fetch the tariff settings
                tariffSettings = await self._connection.get(
                    "/api/EnergySetup/GetDualTariffEnergyPrices?hubId="
                    + str(self._connection.hub_id),
                    oauth=True,
                )
                # An account without a tariff answers with an empty list
                tariffs = tariffSettings["content"]
                if not tariffs:
                    self._extra_data["energy_setup_id"] = None
                    self._extra_data["energy_setup"] = None
                    return
                # iterate through the settings and only save the relevant information
                self._extra_data["energy_setup_id"] = tariffs[0]["energySetupId"]
                tariffsToSave = []
                for tariff in tariffs:
                    tariffToAdd = {}
                    tariffToAdd["days"] = tariff["days"]
                    tariffToAdd["tariffs"] = tariff["tariffs"]
                    # remove the IDs from the tariff bands - they're auto generated by the server
                    for tariffBand in tariffToAdd["tariffs"]:
                        del tariffBand["id"]
                    tariffsToSave.append(tariffToAdd)
                self._extra_data["energy_setup"] = tariffsToSave

    @property
    def kind(self):
        return LIBBI

    @property
    def status(self):
        """Get current known status"""
        code = self._data.get("sta", 1)
        if code in STATES:
            return STATES[code]
        # Unknown code: None, like the Zappi and Eddi
        return None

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
        return self._data.get("vol", 0) / 10

    @property
    def consumed_session(self):
        """Energy diverted this session kWh"""
        return self._data.get("che", 0)

    @property
    def power_grid(self):
        """Grid power in W"""
        return self._data.get("grd", 0)

    @property
    def power_generated(self):
        """Generated power in W"""
        return self._data.get("gen", 0)

    @property
    def energy_total(self):
        """Device total energy from history data"""
        return self.history_data.get("device_total", 0)

    @property
    def energy_green(self):
        """Device green energy from history data"""
        return self.history_data.get("device_green", 0)

    @property
    def state_of_charge(self):
        """State of Charge in %"""
        return self._data.get("soc", 0)

    @property
    def priority(self):
        """Current priority"""
        return self._data.get("pri")

    @property
    def battery_size(self):
        """Battery size in kwh"""
        return self._data.get("mbc", 0) / 1000

    @property
    def inverter_size(self):
        """Inverter size in kwh"""
        return self._data.get("mic", 0) / 1000

    @property
    def grid_import(self):
        """Grid import from history data"""
        return self.history_data.get("grid_import", 0)

    @property
    def grid_export(self):
        """Grid export from history data"""
        return self.history_data.get("grid_export", 0)

    @property
    def battery_charge(self):
        """Battery charge from history data"""
        return self.history_data.get("battery_charge", 0)

    @property
    def battery_discharge(self):
        """Battery discharge from history data"""
        return self.history_data.get("battery_discharge", 0)

    @property
    def generated(self):
        """Solar generation from history data"""
        return self.history_data.get("generated", 0)

    @property
    def charge_from_grid(self):
        """Is charging from the grid enabled?"""
        if self._connection.app_email and self._connection.app_password:
            return self._extra_data.get("charge_from_grid")
        else:
            return None

    @property
    def charge_target(self):
        """Libbi charge target"""
        if self._connection.app_email and self._connection.app_password:
            return self._extra_data.get("charge_target", 0) / 1000
        else:
            return None

    @property
    def energy_provider(self):
        """Energy provider information"""
        if self._connection.app_email and self._connection.app_password:
            return self._extra_data.get("energy_provider")
        else:
            return None

    @property
    def energy_setup_id(self):
        """Energy setup ID"""
        if self._connection.app_email and self._connection.app_password:
            return self._extra_data.get("energy_setup_id")
        else:
            return None

    @property
    def energy_setup(self):
        """Energy setup information"""
        if self._connection.app_email and self._connection.app_password:
            return self._extra_data.get("energy_setup")
        else:
            return None

    @property
    def prefix(self):
        return "L"

    def get_mode_description(self, mode: str):
        """Get the mode name as returned by myenergi API. E.g. Normal mode is BALANCE"""
        for k in LIBBI_MODE_CONFIG:
            if LIBBI_MODE_CONFIG[k]["mode_name"] == mode:
                return k
        return "???"

    async def set_operating_mode(self, mode: str):
        """Set operating mode"""
        print("current mode", self.get_mode_description(self._data["lmo"]))
        mode_int = LIBBI_MODE_CONFIG[mode.capitalize()]["mode_int"]
        await self._connection.get(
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
        await self._connection.get(
            f"/cgi-set-priority-{self.prefix}{self._serialno}-{int(priority)}"
        )
        self._data["pri"] = int(priority)
        return True

    async def set_charge_target(self, charge_target: float):
        """Set charge target"""
        if self._connection.app_email and self._connection.app_password:
            await self._connection.put(
                f"/api/AccountAccess/{self._serialno}/TargetEnergy?targetEnergy={charge_target}",
                oauth=True,
            )
            self._extra_data["charge_target"] = charge_target
            return True
        else:
            return False

    async def get_tariff(self):
        """Get tariff (price bands, slots)"""
        # Condense the raw energy_setup into a compact representation:
        # find the price that covers the most minutes per day-group, declare it as
        # default_price and only list the remaining (non-default) bands.
        # Field names are also normalised: fromMinutes->from, toMinutes->to.
        if self.energy_setup is None:
            return None

        condensed = []
        for block in self.energy_setup:
            # A block without price bands has no usable tariff
            if not block.get("tariffs"):
                continue
            # Tally total minutes covered by each price.
            minutes_per_price = {}
            for band in block.get("tariffs", []):
                p = band["price"]
                duration = band["toMinutes"] - band["fromMinutes"]
                minutes_per_price[p] = minutes_per_price.get(p, 0) + duration

            # The price covering the most time becomes the default.
            default_price = max(minutes_per_price, key=lambda p: minutes_per_price[p])

            # Only keep bands whose price differs from the default.
            non_default_bands = [
                {
                    "from": band["fromMinutes"],
                    "to": band["toMinutes"],
                    "price": band["price"],
                }
                for band in block.get("tariffs", [])
                if band["price"] != default_price
            ]

            condensed_block = {
                "days": block["days"],
                "default_price": default_price,
                "bands": non_default_bands,
            }
            condensed.append(condensed_block)

        return condensed or None

    async def set_tariff(self, tariff):
        """Set tariff (price bands, slots)"""
        #  example tariff config
        #  [
        #    {
        #      "default_price" : 15,
        #      "days" : [
        #        0,
        #        1,
        #        2
        #      ],
        #      "bands" : [
        #        {
        #          "from" : 120,
        #          "to" : 300,
        #          "price" : 1
        #        }
        #      ]
        #   }
        # ]
        #
        # Saving replaces the tariff setup of the account, which needs its id
        if self._extra_data.get("energy_setup_id") is None:
            _LOGGER.debug("No tariff setup on the account to update")
            return False

        # sanity checks first - is it actually a valid JSON
        try:
            js = json.loads(tariff)
        except ValueError:
            _LOGGER.debug("Invalid JSON format for tariff configuration")
            return False

        if not isinstance(js, list):
            _LOGGER.debug(
                "Invalid JSON format for tariff configuration: expected a list"
            )
            return False

        # do we have all the days specified
        day_usage_count = [0, 0, 0, 0, 0, 0, 0]
        for tariff_block in js:
            if not isinstance(tariff_block, dict):
                return False

            days = tariff_block.get("days")
            if not isinstance(days, list):
                return False

            for day in days:
                if not isinstance(day, int) or day < 0 or day > 6:
                    return False
                day_usage_count[day] = day_usage_count[day] + 1

        if any(count != 1 for count in day_usage_count):
            return False

        _LOGGER.debug(
            "All days are present and appear only once, proceeding with translation"
        )

        translated_tariff = []
        for tariff_block in js:
            default_price = tariff_block.get("default_price")
            if default_price is not None and not isinstance(
                default_price, (int, float)
            ):
                _LOGGER.debug("Invalid default price, must be a number")
                return False

            bands = tariff_block.get("bands", [])
            if not isinstance(bands, list):
                _LOGGER.debug("Invalid bands, must be a list")
                return False

            explicit_bands = []
            for band in bands:
                if not isinstance(band, dict):
                    _LOGGER.debug("Invalid band, must be a dictionary")
                    return False

                start = band.get("from")
                end = band.get("to")
                price = band.get("price")
                if (
                    not isinstance(start, int)
                    or not isinstance(end, int)
                    or start < 0
                    or end > 1440
                    or start >= end
                    or (start % 30) != 0
                    or (end % 30) != 0
                    or not isinstance(price, (int, float))
                ):
                    _LOGGER.debug(
                        "Invalid band, must have valid 'from', 'to', and 'price' values"
                    )
                    return False

                explicit_bands.append(
                    {
                        "fromMinutes": start,
                        "toMinutes": end,
                        "price": float(price),
                    }
                )

            explicit_bands.sort(key=lambda b: b["fromMinutes"])
            merged_bands = []
            cursor = 0

            for band in explicit_bands:
                if band["fromMinutes"] < cursor:
                    return False

                if band["fromMinutes"] > cursor:
                    if default_price is None:
                        _LOGGER.debug(
                            "Bands do not cover the full day and no default_price is set"
                        )
                        return False
                    merged_bands.append(
                        {
                            "fromMinutes": cursor,
                            "toMinutes": band["fromMinutes"],
                            "price": float(default_price),
                        }
                    )

                merged_bands.append(band)
                cursor = band["toMinutes"]

            if cursor < 1440:
                if default_price is None:
                    _LOGGER.debug(
                        "Bands do not cover the full day and no default_price is set"
                    )
                    return False
                merged_bands.append(
                    {
                        "fromMinutes": cursor,
                        "toMinutes": 1440,
                        "price": float(default_price),
                    }
                )

            # Keep payload concise by merging adjacent slots with identical price.
            compacted_bands = []
            for band in merged_bands:
                if (
                    compacted_bands
                    and compacted_bands[-1]["toMinutes"] == band["fromMinutes"]
                    and compacted_bands[-1]["price"] == band["price"]
                ):
                    compacted_bands[-1]["toMinutes"] = band["toMinutes"]
                else:
                    compacted_bands.append(band)

            translated_tariff.append(
                {
                    "days": tariff_block["days"],
                    "tariffs": compacted_bands,
                    "energySetupId": self._extra_data.get("energy_setup_id"),
                }
            )

        if not (self._connection.app_email and self._connection.app_password):
            return False

        await self._connection.post(
            "/api/EnergySetup/SaveDualTariffEnergyPrices",
            data=translated_tariff,
            oauth=True,
        )

        # Keep translated format in cache for future refresh/show calls.
        self._extra_data["energy_setup"] = translated_tariff

        return True

    def showTariff(self):
        # return the tariff settings in a human readable format
        #
        # Days: Mon, Tue, Wed, Sat
        #                            1 1  1 1 1 1  1   1 1 2 2 2 2
        #      |0 1 2 3 4 5 |6 7 8 9 0 1 |2 3 4 5 6 7 |8 9 0 1 2 3
        # -----+------------+------------+------------+------------
        #  15p |XXXX------XX|XXXXXXXXXXXX|XXXXXXXXXXXX|XXXXXXXXXXXX
        #   1p |----XXXXXX--|------------|------------|------------

        header = "Tariff settings"
        header = header.center(80, "-")
        ret = header + "\n"

        # iterate through the energy setup array
        day_names = [
            "Sun",
            "Mon",
            "Tue",
            "Wed",
            "Thu",
            "Fri",
            "Sat",
        ]
        for tariff in self.energy_setup:
            ret = ret + "Days: "
            for day in tariff["days"]:
                ret = ret + f"{day_names[day]} "
            ret = ret + "\n\n"
            # visual representation of the timeslots
            ret = ret + "     |            |        1 1 |1 1 1 1 1 1 |1 1 2 2 2 2\n"
            ret = ret + "     |0 1 2 3 4 5 |6 7 8 9 0 1 |2 3 4 5 6 7 |8 9 0 1 2 3\n"
            ret = ret + "=====+============+============+============+============\n"

            # first get the different price bands (and sort them)
            prices = []
            for band in tariff["tariffs"]:
                if band["price"] not in prices:
                    prices.append(band["price"])
            prices.sort()

            # pre-fill the price bands with 'off' values
            bands_visual = {}
            for band in prices:
                bands_visual[band] = (
                    "------------|------------|------------|------------"
                )

            # now toggle the slots in the various bands
            for band in tariff["tariffs"]:
                p = band["price"]
                t = band["fromMinutes"]
                while t < band["toMinutes"]:
                    # calculate slot position and adjust it for the 6h separators
                    i = int(t / 30)
                    i = i + int(i / 12)
                    bands_visual[p] = (
                        bands_visual[p][:i] + "X" + bands_visual[p][i + 1 :]
                    )
                    t = t + 30

            # finally print the various bands
            for p in prices:
                formatted_price = str(int(p)) + "p"
                formatted_price = formatted_price.center(5)
                ret = ret + f"{formatted_price}|{bands_visual[p]}\n"

            ret = ret + "\n"
        ret = ret + "\n"

        return ret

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
        ret = ret + f"CT 1 {self.ct1.name} {self.ct1.power}W phase {self.ct1.phase}\n"
        ret = ret + f"CT 2 {self.ct2.name} {self.ct2.power}W phase {self.ct2.phase}\n"
        ret = ret + f"CT 3 {self.ct3.name} {self.ct3.power}W phase {self.ct3.phase}\n"
        ret = ret + f"CT 4 {self.ct4.name} {self.ct4.power}W phase {self.ct4.phase}\n"
        ret = ret + f"CT 5 {self.ct5.name} {self.ct5.power}W phase {self.ct5.phase}\n"
        ret = ret + f"CT 6 {self.ct6.name} {self.ct6.power}W phase {self.ct6.phase}\n"
        for key in self.ct_keys:
            ret = ret + f"Energy {key} {self.history_data.get(key, 0)}Wh\n"

        # print energy provider info along with tariff settings
        if self.energy_provider is not None:
            header = "Energy provider"
            header = header.center(80, "-")
            ret = ret + "\n" + header + "\n"
            ret = ret + f"Provider: {self.energy_provider['energyProvider']}\n"
            ret = ret + f"Tariff: {self.energy_provider['tariffName']}\n"

            if self.energy_setup is not None:
                ret = ret + "\n" + self.showTariff()

        if not self._connection.app_email or not self._connection.app_password:
            ret += "No app credentials provided - the above information might not be totally accurate\n"
        return ret
