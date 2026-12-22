from datetime import UTC
from datetime import datetime

import pytest

from pymyenergi import HOUR
from pymyenergi.zappi import Zappi

pytestmark = pytest.mark.asyncio


class HistoryConnection:
    """One hour of history with 1 kWh of boosted energy (in joules)."""

    async def get(self, url, data=None, oauth=False):
        return {"U1": [{"h1b": 3_600_000}]}


async def test_energy_boost_comes_from_the_history():
    """The boosted energy of the day is reported, not always 0."""
    zappi = Zappi(HistoryConnection(), 1, {"sno": 1})
    await zappi.refresh_history_data(datetime.now(UTC), 1, HOUR)

    assert zappi.energy_boost == 1.0
