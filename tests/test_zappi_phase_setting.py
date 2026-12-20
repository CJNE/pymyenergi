from unittest.mock import AsyncMock

import pytest

from pymyenergi.zappi import Zappi

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize(
    "phase,command_code,stored",
    [
        ("1", 0, "SINGLE_PHASE"),
        ("3", 1, "THREE_PHASE"),
        ("auto", 2, "AUTO"),
    ],
)
async def test_set_phase_setting_updates_what_num_phases_reads(
    phase, command_code, stored
):
    """After a successful command num_phases shows the new setting without a refresh."""
    connection = AsyncMock()
    zappi = Zappi(connection, 16042300, {"phaseSetting": "SINGLE_PHASE"})

    assert await zappi.set_phase_setting(phase) is True

    connection.get.assert_awaited_once_with(
        f"/cgi-zappi-phase-setting-Z16042300-{command_code}"
    )
    assert zappi.data["phaseSetting"] == stored
    assert zappi.num_phases == phase


@pytest.mark.parametrize("invalid", ["2", "three", None])
async def test_set_phase_setting_rejects_unknown_value_before_calling_api(invalid):
    """An unsupported value raises ValueError and sends no request."""
    connection = AsyncMock()
    zappi = Zappi(connection, 16042300, {"phaseSetting": "SINGLE_PHASE"})

    with pytest.raises(ValueError, match="Phase setting"):
        await zappi.set_phase_setting(invalid)

    connection.get.assert_not_awaited()
    assert zappi.num_phases == "1"
