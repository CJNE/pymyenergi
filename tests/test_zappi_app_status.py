"""Zappi.app_status: the status text the myenergi app shows, from `zsh`"""

from unittest.mock import AsyncMock

import pytest

from pymyenergi.zappi import Zappi


def zappi(data):
    return Zappi(AsyncMock(), 16042300, data)


@pytest.mark.parametrize(
    "zsh,expected",
    [
        (1, "ev disconnected"),
        (2, "ev disconnected"),
        (4, "waiting for surplus"),
        (8, "waiting for ev"),
        (10, "ev is full"),
        (12, "charging..."),
        (52, "phase switching in progress"),
        (53, "charging stopped"),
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


@pytest.mark.parametrize(
    "lck,sta,expected",
    [
        # Locked now (bit 0) and charging not allowed (bit 4 off)
        (0b00001, 1, "zappi locked"),
        # Locked, but a charge is allowed: the app goes by sta
        (0b10001, 3, "charging..."),
        (0b10000, 1, "waiting for surplus"),
        (0b10000, 4, "boosting..."),
        (0b10000, 5, "ev is full"),
        (0b10000, 9, "waiting for ev"),
    ],
)
def test_app_status_for_zsh_6_is_locked_only_when_no_charge_is_allowed(
    lck, sta, expected
):
    """zsh 6 reads as in the app: the lock bits decide, otherwise sta does."""
    assert zappi({"zsh": 6, "lck": lck, "sta": sta}).app_status == expected
