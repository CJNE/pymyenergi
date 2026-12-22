from datetime import UTC
from datetime import datetime

import pytest

from pymyenergi import HOUR
from pymyenergi.client import MyenergiClient
from pymyenergi.exceptions import MyenergiException
from pymyenergi.exceptions import TimeoutException
from pymyenergi.zappi import Zappi

ERROR_BODY = {"status": "-14", "statustext": "Server busy"}
KEYS = {"H1234": [{"key": "siteName", "val": "Test Site"}]}


class FakeConnection:
    username = "1234"

    def __init__(self, responses):
        self.responses = responses

    async def get(self, url, data=None, oauth=False):
        for prefix, body in self.responses.items():
            if url.startswith(prefix):
                return body
        raise AssertionError(f"unexpected url {url}")


@pytest.mark.asyncio
async def test_refresh_error_body_raises_myenergi_exception():
    conn = FakeConnection({"/cgi-get-app-key-": KEYS, "/cgi-jstatus-": ERROR_BODY})
    with pytest.raises(MyenergiException, match="Server busy"):
        await MyenergiClient(conn).refresh()


@pytest.mark.asyncio
async def test_refresh_error_body_for_keys_is_not_cached():
    conn = FakeConnection({"/cgi-get-app-key-": ERROR_BODY, "/cgi-jstatus-": []})
    client = MyenergiClient(conn)
    with pytest.raises(MyenergiException, match="Server busy"):
        await client.refresh()
    conn.responses["/cgi-get-app-key-"] = KEYS
    await client.refresh()
    assert client.site_name == "Test Site"


@pytest.mark.asyncio
async def test_history_error_body_raises_myenergi_exception():
    conn = FakeConnection({"/cgi-jdayhour-": ERROR_BODY})
    zappi = Zappi(conn, 12345678, {"sno": 12345678})
    with pytest.raises(MyenergiException, match="Server busy"):
        await zappi.refresh_history_data(datetime.now(UTC), 24, HOUR)


def test_exception_messages_are_never_empty():
    assert str(TimeoutException()) == "TimeoutException"
    assert str(MyenergiException(500)) == "SERVER_ERROR"
    assert str(MyenergiException("boom")) == "boom"
