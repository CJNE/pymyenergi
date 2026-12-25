from datetime import UTC
from datetime import datetime
from unittest.mock import AsyncMock

from pymyenergi.client import MyenergiClient
from pymyenergi.libbi import Libbi


def test_history_totals_fall_back_to_libbi():
    """A site with only a Libbi (no vhub) takes its history totals from the Libbi."""
    client = MyenergiClient(AsyncMock())
    libbi = Libbi(AsyncMock(), 123)
    libbi.history_data = {
        "generated": 1.5,
        "grid_import": 2.0,
        "grid_export": 3.0,
        "device_green": 4.0,
    }
    midnight = datetime(2026, 1, 5, tzinfo=UTC)
    libbi.history_start = midnight
    client.devices = {123: libbi}

    client._calculate_history_totals(midnight)

    assert client.energy_generated == 1.5
    assert client.energy_imported == 2.0
    assert client.energy_exported == 3.0
    assert client.energy_green == 4.0
