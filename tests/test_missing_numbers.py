"""A number the API leaves out is None; 0 is only passed on when it was sent.

History rows are different: there the API leaves out every zero, so a key that is
missing from a row counts as 0.
"""

from datetime import UTC
from datetime import datetime

import pytest

from pymyenergi.client import MyenergiClient
from pymyenergi.eddi import Eddi
from pymyenergi.harvi import Harvi
from pymyenergi.libbi import Libbi
from pymyenergi.zappi import Zappi

# device class, API key, property
NUMBERS = [
    (Zappi, "vol", "supply_voltage"),
    (Zappi, "grd", "power_grid"),
    (Zappi, "gen", "power_generated"),
    (Eddi, "vol", "supply_voltage"),
    (Eddi, "grd", "power_grid"),
    (Eddi, "gen", "power_generated"),
    (Eddi, "che", "consumed_session"),
    (Libbi, "vol", "supply_voltage"),
    (Libbi, "grd", "power_grid"),
    (Libbi, "gen", "power_generated"),
    (Libbi, "che", "consumed_session"),
    (Libbi, "soc", "state_of_charge"),
    (Libbi, "mbc", "battery_size"),
    (Libbi, "mic", "inverter_size"),
]


@pytest.mark.parametrize("device_class,key,name", NUMBERS)
def test_missing_number_is_none_and_zero_is_zero(device_class, key, name):
    """Left out or null reads as None, a real 0 stays 0."""
    assert getattr(device_class(None, 1, {}), name) is None
    assert getattr(device_class(None, 1, {key: None}), name) is None
    assert getattr(device_class(None, 1, {key: 0}), name) == 0


@pytest.mark.parametrize(
    "device_class,names",
    [
        (Zappi, ["energy_boost", "energy_green", "energy_total"]),
        (Eddi, ["energy_green", "energy_total"]),
        (
            Libbi,
            [
                "energy_green",
                "energy_total",
                "grid_import",
                "grid_export",
                "battery_charge",
                "battery_discharge",
                "generated",
            ],
        ),
    ],
)
def test_energy_is_none_until_the_history_is_read(device_class, names):
    """Before the first history read the energy is not known."""
    device = device_class(None, 1, {})
    assert [getattr(device, name) for name in names] == [None] * len(names)


@pytest.mark.parametrize("device_class", [Zappi, Eddi, Harvi, Libbi])
def test_missing_clamp_power_is_none(device_class):
    """A clamp without a power reading has no power, not 0 W."""
    device = device_class(None, 1, {"ectt1": "Grid", "ectt2": "Grid", "ectp2": 0})
    assert device.ct1.power is None
    assert device.ct2.power == 0


@pytest.mark.parametrize(
    "powers,total",
    [
        ({}, None),
        ({"ectp1": 0}, 0),
        ({"ectp1": 1400}, 1400),
        ({"ectp1": 1400, "ectp2": 1500}, 2900),
    ],
)
def test_clamp_totals_add_up_the_readings_that_were_sent(powers, total):
    """The total skips a missing reading and is None when none was sent."""
    data = {"sno": 1, "ectt1": "Internal Load", "ectt2": "Internal Load", **powers}
    zappi = Zappi(None, 1, data)
    assert zappi.ct_groups == {"ct_internal_load": total}

    client = MyenergiClient(None)
    client.devices = {1: zappi}
    client._calculate_totals()
    assert client.power_charging == total
    # The key stays, so callers can see that there is such a clamp
    assert client.get_power_totals()["Internal Load"] == total


def site(data):
    client = MyenergiClient(None)
    client.devices = {1: Zappi(None, 1, {"sno": 1, **data})}
    client._calculate_totals()
    midnight = datetime(2026, 1, 5, tzinfo=UTC)
    client.devices[1].history_start = midnight  # read, but without any value
    client._calculate_history_totals(midnight)
    return client


def test_site_values_are_none_when_nothing_was_sent():
    """The site does not claim 0 W or 0 kWh for what it does not know."""
    client = site({})
    assert client.power_grid is None
    assert client.power_generation is None
    assert client.power_charging is None
    assert client.power_battery is None
    assert client.voltage_grid is None
    assert client.consumption_home is None
    assert client.energy_imported is None
    assert client.energy_exported is None
    assert client.energy_generated is None
    assert client.energy_green is None


def test_site_values_before_the_first_refresh_are_none():
    """The same before anything was read at all."""
    client = MyenergiClient(None)
    assert client.power_grid is None
    assert client.energy_imported is None
    assert client.consumption_home is None


def test_real_zeros_of_the_site_stay_zero():
    """0 W on the grid and 0 W solar are real readings."""
    client = site({"grd": 0, "gen": 0})
    assert client.power_grid == 0
    assert client.power_generation == 0
    assert client.consumption_home == 0


def test_home_consumption_needs_the_grid_power():
    """Only the grid power is needed; an idle charger or no solar is left out."""
    assert site({"grd": 500}).consumption_home == 500
    assert site({"gen": 500}).consumption_home is None
