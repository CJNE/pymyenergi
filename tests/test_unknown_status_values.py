import pytest

from pymyenergi.eddi import Eddi
from pymyenergi.zappi import Zappi

BAD_INDEXES = [None, 99, -1, "3"]


@pytest.mark.parametrize("zmo", BAD_INDEXES)
def test_zappi_charge_mode_is_none_for_an_unknown_value(zmo):
    """A missing or out-of-range zmo gives None, not an IndexError or TypeError."""
    assert Zappi(None, 1, {"zmo": zmo}).charge_mode is None


@pytest.mark.parametrize("sta", BAD_INDEXES)
def test_zappi_status_is_none_for_an_unknown_value(sta):
    """The same for sta."""
    assert Zappi(None, 1, {"sta": sta}).status is None


@pytest.mark.parametrize("sta", BAD_INDEXES)
def test_eddi_status_is_none_for_an_unknown_value(sta):
    """The same for the Eddi."""
    assert Eddi(None, 1, {"sta": sta}).status is None


def test_known_values_and_missing_keys_are_unchanged():
    """Valid indexes still map to their names; a missing key keeps its old default."""
    assert Zappi(None, 1, {"zmo": 2, "sta": 3}).charge_mode == "Eco"
    assert Zappi(None, 1, {"zmo": 2, "sta": 3}).status == "Charging"
    assert Zappi(None, 1, {}).charge_mode == "None"
    assert Zappi(None, 1, {}).status == "Paused"
    assert Eddi(None, 1, {"sta": 1}).status == Eddi(None, 1, {}).status
