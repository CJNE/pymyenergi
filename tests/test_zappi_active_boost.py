"""Zappi.active_boost: which boost is running, from the `bsm`, `bss` and `bst` flags"""

from unittest.mock import AsyncMock

import pytest

from pymyenergi.zappi import Zappi


@pytest.mark.parametrize(
    "data,expected",
    [
        ({"bsm": 1, "bss": 0, "bst": 0}, "Manual"),
        ({"bsm": 0, "bss": 1, "bst": 0}, "Smart"),
        ({"bsm": 0, "bss": 0, "bst": 1}, "Timer"),
        ({"bsm": 0, "bss": 0, "bst": 0}, "None"),
        ({"bsm": 1, "bss": 1, "bst": 1}, "Manual"),
        ({"bss": 1, "bst": 1}, "Smart"),
        ({}, None),
        ({"bsm": 2, "bss": 0, "bst": 0}, None),
        ({"bsm": 2, "bss": 1}, "Smart"),
    ],
)
def test_active_boost(data, expected):
    """Manual wins over smart, smart over timer; no flags at all is unknown."""
    assert Zappi(AsyncMock(), 16042300, data).active_boost == expected
