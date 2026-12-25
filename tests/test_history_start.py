from datetime import UTC
from datetime import datetime

import pytest

from pymyenergi import HOUR
from pymyenergi.exceptions import MyenergiException
from pymyenergi.zappi import Zappi

pytestmark = pytest.mark.asyncio

MONDAY = datetime(2026, 12, 21, tzinfo=UTC)
TUESDAY = datetime(2026, 12, 22, tzinfo=UTC)


class Conn:
    reply = {"U1": []}

    async def get(self, url, data=None, oauth=False):
        return self.reply


async def test_a_device_knows_from_when_its_history_counts():
    """A failed read keeps the old values, so also their start."""
    conn = Conn()
    zappi = Zappi(conn, 1, {"sno": 1})
    assert zappi.history_start is None

    await zappi.refresh_history_data(MONDAY, 24, HOUR)
    assert zappi.history_start == MONDAY

    conn.reply = {"status": -14}
    with pytest.raises(MyenergiException):
        await zappi.refresh_history_data(TUESDAY, 24, HOUR)
    assert zappi.history_start == MONDAY
