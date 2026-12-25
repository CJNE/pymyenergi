"""Users paste debug logs into public issues, so serial numbers must not be in them.

The hub serial is also the name used to log in to myenergi.
"""

import logging

import httpx
import pytest

from pymyenergi import exceptions
from pymyenergi.client import MyenergiClient
from pymyenergi.connection import Connection
from pymyenergi.exceptions import redact_query
from pymyenergi.exceptions import register_serials
from pymyenergi.exceptions import unexpected_response

SERVER = "s18.myenergi.net"


@pytest.fixture(autouse=True)
def no_known_serials(monkeypatch):
    """Each test starts without serials seen by an earlier one."""
    monkeypatch.setattr(exceptions, "_mock_serials", {})


def test_serials_in_addresses_get_stand_ins():
    """The same stand-ins as ha-myenergi diagnostics, in order of the serials."""
    register_serials([87654321, 12345678])

    assert redact_query("/cgi-jstatus-Z12345678") == "/cgi-jstatus-Z90000001"
    assert redact_query("/cgi-zappi-mode-Z87654321-1-0-0-0000") == (
        "/cgi-zappi-mode-Z90000002-1-0-0-0000"
    )
    assert redact_query("/cgi-jlock-12345678-00000010") == (
        "/cgi-jlock-90000001-00000010"
    )
    assert redact_query("/api/x?serialNo=12345678") == "/api/x?serialNo=***"
    assert redact_query("/cgi-jdayhour-E12345678-2026-12-24-0-24") == (
        "/cgi-jdayhour-E90000001-2026-12-24-0-24"
    )


def test_serials_in_account_paths_get_stand_ins():
    """Libbi settings are read and written on paths that carry the serial."""
    register_serials([12345678])

    assert redact_query("/api/AccountAccess/12345678/LibbiChargeSetup") == (
        "/api/AccountAccess/90000001/LibbiChargeSetup"
    )
    assert redact_query(
        "/api/AccountAccess/12345678/TargetEnergy?targetEnergy=5000"
    ) == ("/api/AccountAccess/90000001/TargetEnergy?targetEnergy=***")


def test_a_serial_not_seen_in_a_refresh_is_hidden():
    """No digit of an unknown serial is shown."""
    assert redact_query("/cgi-jstatus-Z12345678") == "/cgi-jstatus-Z**redacted**"


def test_serials_in_reply_field_names_get_stand_ins():
    """An error lists the reply's field names, which can be serial numbers."""
    register_serials([12345678])

    error = unexpected_response("/cgi-jdayhour-Z12345678-2026", {"U12345678": {}})

    assert "12345678" not in str(error)
    assert "U90000001" in str(error)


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
    assert any("zappi 90000001" in message for message in messages)
    assert any("/cgi-jstatus-*" in message for message in messages)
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

    assert "Adding zappi 90000001 (fwv 3560S5.418)" in caplog.messages
