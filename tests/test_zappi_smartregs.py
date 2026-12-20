from unittest.mock import AsyncMock

import pytest

from pymyenergi.zappi import Zappi

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize(
    "zsh,expected",
    [
        (54, "Charge Start Delay"),
        (55, "Charge Finish Delay"),
        (56, "Smart Charge Delay"),
        (0, "No Delay"),
        (None, "No Delay"),
    ],
)
async def test_smartregs_charge_delay_names_the_zsh_state(zsh, expected):
    """zsh 54/55/56 are the delay states; anything else means no delay."""
    zappi = Zappi(AsyncMock(), 16042300, {"zsh": zsh})
    assert zappi.smartregs_charge_delay == expected


@pytest.mark.parametrize(
    "data,expected", [({"beingTamperedWith": True}, True), ({}, False)]
)
async def test_being_tampered_with_defaults_to_false(data, expected):
    """The flag is only present when the API reports it."""
    assert Zappi(AsyncMock(), 16042300, data).being_tampered_with is expected


async def test_cancel_smartregs_charge_delay_calls_the_api():
    """Cancelling sends the cancel command for this Zappi."""
    connection = AsyncMock()
    zappi = Zappi(connection, 16042300)

    assert await zappi.cancel_smartregs_charge_delay() is True

    connection.get.assert_awaited_once_with(
        "/cgi-cancel-smartregs-charge-delay-Z16042300"
    )


async def test_show_lists_smartregs_state():
    """The CLI summary includes the new fields."""
    zappi = Zappi(AsyncMock(), 16042300, {"zsh": 55, "beingTamperedWith": True})
    text = zappi.show()
    assert "Smartregs charge delay: Charge Finish Delay" in text
    assert "Being tampered with: True" in text
