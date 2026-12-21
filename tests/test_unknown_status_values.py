import pytest

from pymyenergi.eddi import Eddi
from pymyenergi.libbi import Libbi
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


@pytest.mark.parametrize("sta", [None, 3, 99, -1, "5"])
def test_libbi_status_is_none_for_an_unknown_value(sta):
    """An unknown Libbi sta gives None, like the Zappi and Eddi, not the raw code."""
    assert Libbi({}, 1, {"sta": sta}).status is None


def test_libbi_status_known_value_and_missing_key():
    """A known code maps to its name; a missing key keeps the old default (On)."""
    assert Libbi({}, 1, {"sta": 5}).status == "Charging"
    assert Libbi({}, 1, {}).status == "On"
