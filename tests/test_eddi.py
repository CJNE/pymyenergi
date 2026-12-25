from unittest.mock import AsyncMock

import pytest

from pymyenergi.eddi import Eddi


@pytest.mark.asyncio
async def test_refresh(eddi_fetch_data_fixture):
    """A refresh replaces the serial and session energy with those of the reply."""
    eddi = Eddi({}, 16042300)
    await eddi.refresh()
    assert eddi.serial_number == 10088800
    assert eddi.consumed_session == 8.2


@pytest.mark.asyncio
async def test_boost(eddi_fetch_data_fixture):
    """A boost sends the code of the chosen heater or relay, and the minutes."""
    eddi = Eddi(type("", (), {})(), 16042300)
    mock_get = AsyncMock()
    eddi._connection.get = mock_get
    await eddi.manual_boost("Relay 1", 400)
    mock_get.assert_awaited_with("/cgi-eddi-boost-E16042300-10-11-400")
    await eddi.manual_boost("Heater 1", 300)
    mock_get.assert_awaited_with("/cgi-eddi-boost-E16042300-10-1-300")
    await eddi.manual_boost("heater1", 300)
    mock_get.assert_awaited_with("/cgi-eddi-boost-E16042300-10-1-300")


def test_probe_reading_127_means_no_probe():
    """An Eddi sends 127 for a probe that is not plugged in; it reads as -1, like a missing one."""
    eddi = Eddi(None, 1, {"tp1": 127, "tp2": 48})
    assert eddi.temp_1 == -1
    assert eddi.temp_2 == 48
    assert "Temp" in eddi.show()  # probe 2 is listed
    assert "127" not in eddi.show()  # probe 1 is not


def test_eddi_plus_has_ct4_to_ct6():
    """An Eddi+ sends three more clamps; they are read like the first three."""
    eddi = Eddi(None, 1, {"ectt4": "Grid", "ectp4": 572, "ectt6": "Grid"})
    assert eddi.ct4.name == "Grid"
    assert eddi.ct4.power == 572
    assert eddi.ct5.name == "None"
    assert eddi.ct6.power is None
    assert eddi.ct_keys == {"ct_grid": 2}
    assert eddi.ct_groups == {"ct_grid": 572}
    assert "CT 4 Grid 572W" in eddi.show()
    assert "CT 5" not in eddi.show()
