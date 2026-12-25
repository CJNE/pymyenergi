from types import SimpleNamespace
from unittest.mock import AsyncMock

from pymyenergi import LIBBI
from pymyenergi.client import MyenergiClient


def test_history_totals_fall_back_to_libbi():
    """A site with only a Libbi (no vhub) takes its history totals from the Libbi."""
    client = MyenergiClient(AsyncMock())
    client.devices = {
        123: SimpleNamespace(
            kind=LIBBI,
            is_vhub_enabled=False,
            missing_since=None,
            history_data={
                "generated": 1.5,
                "grid_import": 2.0,
                "grid_export": 3.0,
                "device_green": 4.0,
            },
        )
    }

    client._calculate_history_totals()

    assert client.energy_generated == 1.5
    assert client.energy_imported == 2.0
    assert client.energy_exported == 3.0
    assert client.energy_green == 4.0
