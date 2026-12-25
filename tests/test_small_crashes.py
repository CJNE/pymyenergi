from unittest.mock import AsyncMock

import httpx
import pytest

from pymyenergi.client import MyenergiClient
from pymyenergi.connection import Connection

pytestmark = pytest.mark.asyncio


async def test_an_empty_group_in_the_status_reply_is_skipped():
    """It names no device type, so there is nothing to read in it."""
    conn = AsyncMock(username="10000000", app_email=None, app_password=None)
    conn.get.side_effect = [{"H10000000": []}, [{}, {"harvi": [{"sno": 1}]}]]
    client = MyenergiClient(conn)

    await client.refresh()

    assert list(client.devices) == [1]


async def test_close_closes_the_http_client_the_connection_made():
    """A caller without its own client can release the sockets."""
    conn = Connection("10000000", "key")

    await conn.close()

    assert conn.asyncClient.is_closed


async def test_close_leaves_the_callers_http_client_open():
    """Home Assistant shares its client; closing it would break others."""
    async with httpx.AsyncClient() as shared:
        await Connection("10000000", "key", asyncClient=shared).close()

        assert not shared.is_closed
