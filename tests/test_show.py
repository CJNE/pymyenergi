"""The text that `show` and `overview` print."""

from unittest.mock import AsyncMock

import pytest

from pymyenergi.client import MyenergiClient
from pymyenergi.eddi import Eddi
from pymyenergi.exceptions import MyenergiException
from pymyenergi.harvi import Harvi
from pymyenergi.libbi import Libbi
from pymyenergi.zappi import Zappi

DEVICES = [Zappi, Eddi, Harvi, Libbi]


@pytest.mark.parametrize("device", DEVICES)
def test_a_missing_value_is_shown_as_unknown(device):
    """Not as None, with or without a unit. A clamp that is not set up is named None."""
    conn = AsyncMock(has_app_login=True)
    lines = device(conn, 1, {"sno": 1}).show().splitlines()

    assert [line for line in lines if "None" in line] == [
        f"CT {number} None unknown" for number in (1, 2, 3)
    ]


@pytest.mark.parametrize("device", DEVICES)
def test_the_short_form_is_one_line(device):
    """`myenergi list` prints one line for every device."""
    text = device(AsyncMock(has_app_login=False), 1, {"sno": 1}).show(True)

    assert text == text.strip()
    assert "\n" not in text


@pytest.mark.parametrize("device", DEVICES)
def test_a_clamp_is_shown_with_its_power_and_phase(device):
    """Every device prints its clamps the same way."""
    data = {"sno": 1, "ectt1": "Grid", "ectp1": 250, "ect1p": 2}

    assert "CT 1 Grid 250W phase 2\n" in device(AsyncMock(), 1, data).show()


@pytest.mark.asyncio
async def test_overview_works_without_the_energy_of_today():
    """The live values are shown, and energy that could not be read is unknown."""
    conn = AsyncMock(username="10000000", has_app_login=False)
    conn.get.side_effect = [
        {"H10000000": []},
        [{"zappi": [{"sno": 1, "grd": 300}]}],
        MyenergiException(500),
    ]

    text = await MyenergiClient(conn).show()

    assert "Power grid                   : 300W" in text
    assert "Energy imported              : unknown\n" in text
    assert "None" not in text
