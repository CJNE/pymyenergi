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


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "keys",
    [
        {},
        {"H1234": []},
        {"H1234": ["Z12345678"]},
        {"H1234": [{"key": "Z12345678"}]},
        {"H1234": [{"key": "Z12345678", "val": ""}]},
        {"H1234": [{"key": "Z12345678", "val": None}]},
    ],
)
async def test_unusable_name_keys_give_the_default_name(keys):
    """An empty or incomplete name reply falls back to the default name."""
    conn = FakeConnection(
        {
            "/cgi-get-app-key-": keys,
            "/cgi-jstatus-": [{"zappi": [{"sno": 12345678}]}],
        }
    )
    conn.has_app_login = False
    client = MyenergiClient(conn)

    await client.refresh()

    assert client.devices[12345678].name == "zappi-12345678"


@pytest.mark.asyncio
@pytest.mark.parametrize("row", [None, "x", {"imp": None}, {"pect1": "5"}])
async def test_malformed_history_row_raises_myenergi_exception(row):
    """A history row that cannot be added up is a library error, not a TypeError."""
    conn = FakeConnection({"/cgi-jdayhour-": {"U12345678": [row]}})
    zappi = Zappi(conn, 12345678, {"sno": 12345678})

    with pytest.raises(MyenergiException, match="Unexpected response"):
        await zappi.refresh_history_data(datetime.now(UTC), 24, HOUR)


@pytest.mark.asyncio
@pytest.mark.parametrize("zappis", [{"status": -14}, [1], [{"sno": 1}, "x"], None])
async def test_a_device_list_of_another_shape_is_an_error(zappis):
    """A group that does not hold a list of objects is refused, and adds no device."""
    status = [{"eddi": [{"sno": 2}]}, {"zappi": zappis}]
    conn = FakeConnection({"/cgi-get-app-key-": KEYS, "/cgi-jstatus-": status})
    client = MyenergiClient(conn)

    with pytest.raises(MyenergiException, match="Unexpected response from"):
        await client.refresh()

    assert client.devices == {}


@pytest.mark.parametrize(
    ("code", "text"),
    [
        (401, "UNAUTHORIZED"),
        (404, "NOT_FOUND"),
        (405, "MOBILE_ACCESS_DISABLED"),
        (408, "VEHICLE_UNAVAILABLE"),
        (423, "ACCOUNT_LOCKED"),
        (429, "TOO_MANY_REQUESTS"),
        (503, "SERVICE_MAINTENANCE"),
        (504, "UPSTREAM_TIMEOUT"),
        (300, "UNKNOWN_ERROR_300"),
    ],
)
def test_an_http_status_has_a_text(code, text):
    """Logs and the command line show this text."""
    assert str(MyenergiException(code)) == text
