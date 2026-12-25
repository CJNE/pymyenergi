import pytest

from pymyenergi.harvi import Harvi

pytestmark = pytest.mark.asyncio


async def test_refresh(harvi_fetch_data_fixture):
    """A refresh reads the three clamps, and show() lists them."""
    harvi = Harvi({}, 10645200)
    await harvi.refresh()
    assert harvi.serial_number == 10645200
    assert (harvi.ct1.name, harvi.ct1.power, harvi.ct1.phase) == ("Generation", 888, 1)
    assert harvi.ct_groups == {
        "ct_generation": 888,
        "ct_grid": 999,
        "ct_ac_battery": 777,
    }
    assert "CT 2 Grid 999W phase 2" in harvi.show()
