"""Zappi.fault, plugged_in and is_charging: yes/no answers from `zsh` and `pst`"""

from unittest.mock import AsyncMock

import pytest

from pymyenergi.zappi import ZSH_FAULTS
from pymyenergi.zappi import ZSH_STATUS
from pymyenergi.zappi import Zappi


def zappi(data):
    return Zappi(AsyncMock(), 16042300, data)


def test_every_fault_code_has_a_text():
    """zsh 21 to 34, 50, 57 and 58 are the faults, and each has a text."""
    assert ZSH_FAULTS == {*range(21, 35), 50, 57, 58}
    assert ZSH_FAULTS <= ZSH_STATUS.keys()


@pytest.mark.parametrize(
    "zsh,expected",
    [
        (21, "Wrong cable"),
        (22, "Charging error (pilot signal)"),
        (24, "Charging error (output)"),
        (29, "RCD tripped"),
        (34, "Wrong hardware detected"),
        (50, "Charging blocked"),
        (57, "Master lost"),
        (58, "Grid CT lost"),
    ],
)
def test_fault_is_the_text_of_a_fault_code(zsh, expected):
    """A fault reads as the text the app shows for it."""
    assert zappi({"zsh": zsh}).fault == expected


@pytest.mark.parametrize("data", [{}, {"zsh": 12}, {"zsh": 20}, {"zsh": 35}])
def test_fault_is_none_without_a_fault(data):
    """Any other code, and a reply without zsh, is no fault."""
    assert zappi(data).fault is None


@pytest.mark.parametrize(
    "pst,plugged_in,is_charging",
    [
        ("A", False, False),
        ("B1", True, False),
        ("B2", True, False),
        ("C1", True, False),
        ("C2", True, True),
        ("F", None, False),
        (None, None, None),
        ("X", None, False),
        (["B1"], None, False),
        ("U", None, False),
    ],
)
def test_plug_state(pst, plugged_in, is_charging):
    """Only C2 is charging; an unknown code does not say whether a car is plugged in."""
    device = zappi({} if pst is None else {"pst": pst})
    assert device.plugged_in is plugged_in
    assert device.is_charging is is_charging


@pytest.mark.parametrize("zsh", [[29], {"code": 29}])
def test_a_list_or_object_as_zsh_does_not_crash(zsh):
    """A value that is no code at all is no fault and no charge delay."""
    device = zappi({"zsh": zsh})
    assert device.fault is None
    assert device.app_status is None
    assert device.smartregs_charge_delay == "No Delay"
