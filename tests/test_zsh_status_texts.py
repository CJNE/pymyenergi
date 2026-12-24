"""ZSH_STATUS holds the texts the myenergi app (3.18.1) shows, as written there"""

from unittest.mock import AsyncMock

import pytest

from pymyenergi.zappi import Zappi


@pytest.mark.parametrize(
    "zsh,expected",
    [
        (10, "ev is full"),
        (11, "check rcd"),
        (12, "charging..."),
        (54, "waiting..."),
        (59, "Not Operative"),
    ],
)
def test_app_status_is_the_app_text(zsh, expected):
    """Capitals and dots are the app's own."""
    assert Zappi(AsyncMock(), 16042300, {"zsh": zsh}).app_status == expected


@pytest.mark.parametrize(
    "data,expected",
    [
        ({"zsh": 6, "sta": 3, "lck": 0}, "charging..."),
        ({"zsh": 6, "sta": 4, "lck": 0}, "boosting..."),
        ({"zsh": 6, "sta": 5, "lck": 0}, "ev is full"),
        ({"zsh": 6, "lck": 0}, "waiting for ev"),
    ],
)
def test_zsh_6_fallback_is_the_app_text(data, expected):
    """With zsh 6 and a charge allowed the app words `sta` this way."""
    assert Zappi(AsyncMock(), 16042300, data).app_status == expected
