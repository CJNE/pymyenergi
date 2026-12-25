from unittest.mock import AsyncMock

from pymyenergi.client import MyenergiClient
from pymyenergi.eddi import Eddi
from pymyenergi.harvi import Harvi


def site(*clamps: tuple[str, int]) -> MyenergiClient:
    """A site with an Eddi heating at 2698 W and a Harvi with these clamps."""
    eddi = Eddi(
        None,
        10000001,
        {"grd": 16757, "gen": 313, "ectt1": "Internal Load", "ectp1": 2698},
    )
    data = {}
    for number, (kind, power) in enumerate(clamps, start=1):
        data[f"ectt{number}"] = kind
        data[f"ectp{number}"] = power
    harvi = Harvi(None, 10000002, data)
    client = MyenergiClient(AsyncMock())
    client.devices = {10000001: eddi, 10000002: harvi}
    client._calculate_totals()
    return client


def test_home_power_counts_generation_and_battery_clamps():
    """A hybrid inverter feeds the home through "Generation & Battery" clamps.

    Values from a user's 3-phase site, where home power was 1687 W too low.
    """
    client = site(
        ("Generation & Battery", -1857),
        ("Generation & Battery", 2093),
        ("Generation & Battery", 1451),
    )
    assert client.consumption_home == 16757 + 313 + 1687 - 2698


def test_home_power_counts_storage_clamps():
    """A battery on a "Storage" clamp that charges is not used by the home."""
    client = site(("Storage", -1000))
    assert client.consumption_home == 16757 + 313 - 1000 - 2698


def test_home_power_ignores_monitor_clamps():
    """A "Monitor" clamp measures something inside the home, so it adds nothing."""
    client = site(("Monitor", 500))
    assert client.consumption_home == 16757 + 313 - 2698


def test_house_power_uses_the_given_solar_power():
    """Solar measured outside myenergi replaces both of myenergi's solar values.

    The hybrid inverter's clamps measure the same panels, so counting them too
    would count the solar twice. Other batteries still count.
    """
    client = site(("Generation & Battery", 1687), ("Storage", -1000))
    assert client.house_power(2500) == 16757 + 2500 - 1000 - 2698


def test_house_power_is_unknown_without_grid_power():
    """Without a grid value the rest of the sum says nothing."""
    client = MyenergiClient(AsyncMock())
    client._calculate_totals()
    assert client.house_power(2500) is None
