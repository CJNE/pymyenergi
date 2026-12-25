import asyncio

import pytest

from pymyenergi import export_margin
from pymyenergi.export_margin import AppRead

pytestmark = pytest.mark.asyncio


async def test_a_hanging_app_read_is_given_up(monkeypatch, caplog):
    """The poll must not wait out every retry of an app server that hangs."""
    monkeypatch.setattr(export_margin, "APP_READ_TIMEOUT", 0.01)

    async def read():
        await asyncio.sleep(1)

    worked = await asyncio.wait_for(AppRead("export margin").run(read), 0.5)

    assert worked is False
    assert "Could not fetch the export margin: no answer in time" in caplog.text
