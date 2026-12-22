from unittest.mock import AsyncMock

import pytest

from pymyenergi.eddi import Eddi

pytestmark = pytest.mark.asyncio


def make_eddi(sta):
    return Eddi(AsyncMock(), 1, {"sno": 1, "sta": sta})


@pytest.mark.parametrize(
    "sta,expected",
    [(1, "Paused"), (3, "Diverting"), (4, "Boosting"), (5, "Max temp reached")],
)
async def test_normal_keeps_the_status_of_a_running_eddi(sta, expected):
    """Choosing Normal does not change the status of an Eddi that is not stopped."""
    eddi = make_eddi(sta)

    await eddi.set_operating_mode("Normal")

    assert eddi.status == expected


async def test_normal_after_stopped_shows_paused():
    """A stopped Eddi set to Normal shows Paused until the next refresh."""
    eddi = make_eddi(6)

    await eddi.set_operating_mode("Normal")

    assert eddi.status == "Paused"


async def test_stopped_shows_stopped():
    eddi = make_eddi(3)

    await eddi.set_operating_mode("Stopped")

    assert eddi.status == "Stopped"
