from unittest.mock import AsyncMock

from pymyenergi import CT_GENERATION_BATTERY
from pymyenergi import CT_GRID
from pymyenergi import CT_STORAGE
from pymyenergi.client import MyenergiClient
from pymyenergi.harvi import Harvi
from pymyenergi.zappi import Zappi


def test_grid_total_uses_the_zappi_grd_value_when_a_phase_ct_is_missing():
    """A 3-phase Zappi reports only 2 Grid CTs (ectt6 is "None"). The grid total
    must be the Zappi's own `grd` (what the app shows), not the sum of 2 phases."""
    zappi = Zappi(
        None,
        10000221,
        {
            "ectt1": "Internal Load",
            "ectt2": "Internal Load",
            "ectt3": "Internal Load",
            "ectp4": -735,
            "ectp5": -742,
            "ectt4": "Grid",
            "ectt5": "Grid",
            "ectt6": "None",
            "grd": -2279,
            "phaseSetting": "THREE_PHASE",
        },
    )
    client = MyenergiClient(AsyncMock())
    client.devices = {zappi.serial_number: zappi}

    client._calculate_totals()

    assert client.power_grid == -2279
    assert client.get_power_totals()[CT_GRID] == -2279


def test_grid_total_sums_grid_cts_when_the_device_sends_no_grd():
    """Without a `grd` value the grid total falls back to the sum of the Grid CTs."""
    zappi = Zappi(
        None,
        10000221,
        {"ectt1": "Grid", "ectp1": -300, "ectt2": "Grid", "ectp2": -200},
    )
    client = MyenergiClient(AsyncMock())
    client.devices = {zappi.serial_number: zappi}

    client._calculate_totals()

    assert client.power_grid == -500


def test_generation_total_uses_the_device_gen_value():
    """Generation is the device's own `gen`, not the sum of Generation CTs."""
    zappi = Zappi(
        None,
        10000221,
        {
            "ectt1": "Generation",
            "ectp1": 100,
            "ectt2": "Generation",
            "ectp2": 200,
            "gen": 900,
        },
    )
    client = MyenergiClient(AsyncMock())
    client.devices = {zappi.serial_number: zappi}

    client._calculate_totals()

    assert client.power_generation == 900


def test_generation_total_sums_generation_cts_when_the_device_sends_no_gen():
    """Without a `gen` value the generation total falls back to the Generation CTs."""
    zappi = Zappi(
        None,
        10000221,
        {"ectt1": "Generation", "ectp1": 100, "ectt2": "Generation", "ectp2": 200},
    )
    client = MyenergiClient(AsyncMock())
    client.devices = {zappi.serial_number: zappi}

    client._calculate_totals()

    assert client.power_generation == 300


def test_battery_clamps_have_their_own_total():
    """Callers can look up the power of "Storage" and hybrid inverter clamps by name."""
    harvi = Harvi(
        None,
        10000222,
        {
            "ectt1": "Storage",
            "ectp1": 700,
            "ectt2": "Generation & Battery",
            "ectp2": -300,
        },
    )
    client = MyenergiClient(AsyncMock())
    client.devices = {harvi.serial_number: harvi}

    client._calculate_totals()

    totals = client.get_power_totals()
    assert totals[CT_STORAGE] == 700
    assert totals[CT_GENERATION_BATTERY] == -300
