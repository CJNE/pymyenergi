"""ZSH_STATUS holds the texts of the myenergi app (3.18.1), in sentence case"""

from unittest.mock import AsyncMock

import pytest

from pymyenergi.zappi import STA_APP_STATUS
from pymyenergi.zappi import ZSH_STATUS
from pymyenergi.zappi import Zappi


@pytest.mark.parametrize(
    "zsh,expected",
    [
        (10, "EV is full"),
        (11, "Check RCD"),
        (12, "Charging"),
        (54, "Waiting"),
        (59, "Not operative"),
    ],
)
def test_app_status_is_the_app_text(zsh, expected):
    """The app.s words, written in sentence case."""
    assert Zappi(AsyncMock(), 16042300, {"zsh": zsh}).app_status == expected


@pytest.mark.parametrize(
    "data,expected",
    [
        ({"zsh": 6, "sta": 3, "lck": 0}, "Charging"),
        ({"zsh": 6, "sta": 4, "lck": 0}, "Boosting"),
        ({"zsh": 6, "sta": 5, "lck": 0}, "EV is full"),
        ({"zsh": 6, "lck": 0}, "Waiting for EV"),
    ],
)
def test_zsh_6_fallback_is_the_app_text(data, expected):
    """With zsh 6 and a charge allowed the app words `sta` this way."""
    assert Zappi(AsyncMock(), 16042300, data).app_status == expected


@pytest.mark.parametrize(
    "sta,expected", [(1, "Waiting for surplus"), (3, "Charging"), (5, "EV is full")]
)
def test_without_zsh_the_app_status_comes_from_sta(sta, expected):
    """Firmware that sends no zsh gets the app's text for `sta`."""
    assert Zappi(AsyncMock(), 16042300, {"sta": sta}).app_status == expected


def test_every_app_text_is_sentence_case_without_dots():
    """Each text starts with a capital and does not end in dots."""
    for text in [*ZSH_STATUS.values(), *STA_APP_STATUS.values()]:
        assert text[0].isupper(), text
        assert not text.endswith("."), text
