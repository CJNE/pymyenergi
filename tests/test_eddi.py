from unittest.mock import AsyncMock

import pytest

from pymyenergi.eddi import Eddi


@pytest.mark.asyncio
async def test_refresh(eddi_fetch_data_fixture):
    """Test Zappi data"""
    eddi = Eddi({}, 16042300)
    await eddi.refresh()
    assert eddi.serial_number == 10088800
    assert eddi.consumed_session == 8.2


@pytest.mark.asyncio
async def test_boost(eddi_fetch_data_fixture):
    """Test Zappi data"""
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
