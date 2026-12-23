"""Zappi.app_status: the status text the myenergi app shows, from `zsh`"""

from unittest.mock import AsyncMock

import pytest

from pymyenergi.zappi import Zappi


def zappi(data):
    return Zappi(AsyncMock(), 16042300, data)


@pytest.mark.parametrize(
    "zsh,expected",
    [
        (1, "EV disconnected"),
        (2, "EV disconnected"),
        (4, "Waiting for surplus"),
        (8, "Waiting for EV"),
        (10, "EV is full"),
        (12, "Charging"),
        (52, "Phase switching in progress"),
        (53, "Charging stopped"),
        (61, "Session stopped"),
    ],
)
def test_app_status_names_the_zsh_state(zsh, expected):
    """Each zsh code reads as the text the app shows, whatever sta says."""
    assert zappi({"zsh": zsh, "sta": 4}).app_status == expected


@pytest.mark.parametrize("data", [{}, {"zsh": 0}, {"zsh": 20}, {"zsh": 99}])
def test_app_status_is_none_for_a_missing_or_unknown_code(data):
    """A code the app does not name gives None, not a guess."""
    assert zappi(data).app_status is None
