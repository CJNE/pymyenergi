"""Users paste debug logs into public issues, so serial numbers must not be in them.

The hub serial is also the name used to log in to myenergi.
"""

import logging

import httpx
import pytest

from pymyenergi.client import MyenergiClient
from pymyenergi.connection import Connection
from pymyenergi.exceptions import redact_query
from pymyenergi.exceptions import unexpected_response

SERVER = "s18.myenergi.net"


def test_serials_in_addresses_are_masked():
    """Each kind of address keeps only the last three digits of a serial."""
    assert redact_query("/cgi-jstatus-Z12345678") == "/cgi-jstatus-Z***678"
    assert redact_query("/cgi-zappi-mode-Z12345678-1-0-0-0000") == (
        "/cgi-zappi-mode-Z***678-1-0-0-0000"
    )
    assert redact_query("/cgi-jlock-12345678-00000010") == (
        "/cgi-jlock-***678-00000010"
    )
    assert redact_query("/api/x?serialNo=12345678") == "/api/x?serialNo=***"
    assert redact_query("/cgi-jdayhour-E12345678-2026-12-24-0-24") == (
        "/cgi-jdayhour-E***678-2026-12-24-0-24"
    )


def test_serials_in_reply_field_names_are_masked():
    """An error lists the reply's field names, which can be serial numbers."""
    error = unexpected_response("/cgi-jdayhour-Z12345678-2026", {"U12345678": {}})

    assert "12345678" not in str(error)
    assert "U***678" in str(error)


@pytest.mark.asyncio
async def test_a_refresh_logs_no_serials(httpx_mock, caplog):
    """Addresses and device messages of a refresh show no serial number."""
    headers = {"X_MYENERGI-asn": SERVER}
    zappi = {"sno": 12345678, "sta": 1}

    def reply(request):
        if request.url.path == "/cgi-jstatus-*":
            return httpx.Response(200, headers=headers, json=[{"zappi": [zappi]}])
        return httpx.Response(200, headers=headers, json={"H10000000": []})

    httpx_mock.add_callback(reply, is_reusable=True)
    caplog.set_level(logging.DEBUG, logger="pymyenergi")

    async with httpx.AsyncClient() as http:
        client = MyenergiClient(Connection("10000000", "key", asyncClient=http))
        await client.refresh()
        await client.refresh()
        zappi["sno"] = 87654321
        await client.refresh()

    messages = [r.getMessage() for r in caplog.records if r.name.startswith("pymy")]
    assert any("***678" in message for message in messages)
    for serial in ("12345678", "87654321", "10000000"):
        assert not [message for message in messages if serial in message]


@pytest.mark.asyncio
async def test_a_new_device_is_logged_with_its_firmware(httpx_mock, caplog):
    """The firmware tells the model, which a log without diagnostics lacks."""
    headers = {"X_MYENERGI-asn": SERVER}
    zappi = {"sno": 12345678, "fwv": "3560S5.418"}

    def reply(request):
        if request.url.path == "/cgi-jstatus-*":
            return httpx.Response(200, headers=headers, json=[{"zappi": [zappi]}])
        return httpx.Response(200, headers=headers, json={"H10000000": []})

    httpx_mock.add_callback(reply, is_reusable=True)
    caplog.set_level(logging.DEBUG, logger="pymyenergi")

    async with httpx.AsyncClient() as http:
        client = MyenergiClient(Connection("10000000", "key", asyncClient=http))
        await client.refresh()

    assert "Adding zappi ***678 (fwv 3560S5.418)" in caplog.messages
