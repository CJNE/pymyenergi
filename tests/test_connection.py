"""Check how the connection talks to the myenergi cloud.

Requests are caught at the HTTP level with pytest-httpx, so nothing leaves the
machine. The myenergi cloud has a director that tells us which server to use
(the X_MYENERGI-asn header). Every request after that goes to that server.
"""

import asyncio
import json
import logging
import re
import threading
from unittest.mock import MagicMock
from unittest.mock import patch

import httpx
import pytest
import pytest_asyncio
import requests
from botocore.exceptions import ClientError
from botocore.exceptions import EndpointConnectionError
from pycognito.exceptions import ForceChangePasswordException
from pycognito.exceptions import SMSMFAChallengeException

from pymyenergi.connection import Connection
from pymyenergi.exceptions import MyenergiException
from pymyenergi.exceptions import TimeoutException
from pymyenergi.exceptions import WrongAppCredentials
from pymyenergi.exceptions import WrongCredentials

pytestmark = pytest.mark.asyncio

DIRECTOR = "https://director.myenergi.net/cgi-jstatus-E"
SERVER_A = "s18.myenergi.net"
SERVER_B = "s19.myenergi.net"


@pytest_asyncio.fixture(name="connection")
async def connection_fixture():
    async with httpx.AsyncClient() as client:
        yield Connection("10000000", "hub-password", asyncClient=client)


def server_reply(httpx_mock, server, path="/cgi-jstatus-Z", **kwargs):
    """Add a reply from a myenergi server. Real replies always carry the asn header."""
    headers = {"X_MYENERGI-asn": server, **kwargs.pop("headers", {})}
    httpx_mock.add_response(url=f"https://{server}{path}", headers=headers, **kwargs)


def urls(httpx_mock):
    return [str(request.url) for request in httpx_mock.get_requests()]


async def test_requests_go_to_the_server_the_director_names(connection, httpx_mock):
    """The first request asks the director, then the real request goes to its server."""
    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_A})
    server_reply(httpx_mock, SERVER_A, json={"zappi": []})

    assert await connection.get("/cgi-jstatus-Z") == {"zappi": []}
    assert urls(httpx_mock) == [DIRECTOR, f"https://{SERVER_A}/cgi-jstatus-Z"]


async def test_director_is_asked_only_once(connection, httpx_mock):
    """Later requests reuse the server and skip the director."""
    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_A})
    # One reply per request: newer pytest-httpx uses each registered reply once.
    server_reply(httpx_mock, SERVER_A, json={})
    server_reply(httpx_mock, SERVER_A, json={})

    await connection.get("/cgi-jstatus-Z")
    await connection.get("/cgi-jstatus-Z")

    assert urls(httpx_mock).count(DIRECTOR) == 1
    assert len(urls(httpx_mock)) == 3


async def test_digest_login_sends_hub_credentials(connection, httpx_mock):
    """When the cloud asks for a login, the hub serial and password are sent as Digest."""
    challenge = {"WWW-Authenticate": 'Digest realm="MyEnergi", nonce="abc", qop="auth"'}
    httpx_mock.add_response(url=DIRECTOR, status_code=401, headers=challenge)
    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_A})
    server_reply(httpx_mock, SERVER_A, json={})

    await connection.get("/cgi-jstatus-Z")

    login = httpx_mock.get_requests()[1].headers["Authorization"]
    assert login.startswith("Digest ")
    assert 'username="10000000"' in login


async def test_wrong_credentials_are_a_401_that_names_a_server(connection, httpx_mock):
    """A wrong key is refused with a 401 that still names the server, on director and server.

    This is what the real cloud sends (recorded on 18 Dec 2026).
    """
    httpx_mock.add_response(
        url=DIRECTOR, status_code=401, headers={"X_MYENERGI-asn": SERVER_A}
    )
    server_reply(httpx_mock, SERVER_A, status_code=401)

    with pytest.raises(WrongCredentials):
        await connection.get("/cgi-jstatus-Z")


# Replies that do not come from a myenergi server (the error page of a proxy, or
# a login challenge nobody answered) carry no server name, or the name
# "undefined". They say nothing about the credentials, so they must not raise
# WrongCredentials, which makes Home Assistant ask the user to log in again.
NO_SERVER_NAME = [
    pytest.param({}, id="no-header"),
    pytest.param({"headers": {"X_MYENERGI-asn": "undefined"}}, id="undefined"),
    pytest.param({"headers": {"X_MYENERGI-asn": ""}}, id="empty"),
    pytest.param({"headers": {"X_MYENERGI-asn": "  "}}, id="blank"),
]
NO_SERVER_NAME_STATUS = [
    (200, "MISSING_SERVER_NAME"),
    (401, "UNAUTHORIZED"),
    (404, "NOT_FOUND"),
    (429, "TOO_MANY_REQUESTS"),
    (500, "SERVER_ERROR"),
    (502, "UNKNOWN_ERROR_502"),
    (503, "SERVICE_MAINTENANCE"),
    (504, "UPSTREAM_TIMEOUT"),
]


@pytest.mark.parametrize("reply", NO_SERVER_NAME)
@pytest.mark.parametrize(("status", "message"), NO_SERVER_NAME_STATUS)
async def test_director_reply_without_server_name_is_a_server_error(
    connection, httpx_mock, reply, status, message
):
    """A director reply without a server name raises a server error, whatever its status."""
    httpx_mock.add_response(url=DIRECTOR, status_code=status, **reply)

    with pytest.raises(MyenergiException) as error:
        await connection.get("/cgi-jstatus-Z")

    assert not isinstance(error.value, WrongCredentials)
    assert error.value.message == message


@pytest.mark.parametrize("reply", NO_SERVER_NAME)
@pytest.mark.parametrize(("status", "message"), NO_SERVER_NAME_STATUS)
async def test_server_reply_without_server_name_is_a_server_error(
    connection, httpx_mock, reply, status, message
):
    """A server reply without a server name raises a server error, then the director is asked again."""
    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_A})
    httpx_mock.add_response(
        url=f"https://{SERVER_A}/cgi-jstatus-Z", status_code=status, **reply
    )
    with pytest.raises(MyenergiException) as error:
        await connection.get("/cgi-jstatus-Z")
    assert not isinstance(error.value, WrongCredentials)
    assert error.value.message == message

    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_B})
    server_reply(httpx_mock, SERVER_B, json={"ok": 1})
    assert await connection.get("/cgi-jstatus-Z") == {"ok": 1}


async def test_wrong_credentials_on_a_request(connection, httpx_mock):
    """A 401 from the server itself also raises WrongCredentials."""
    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_A})
    server_reply(httpx_mock, SERVER_A, status_code=401)

    with pytest.raises(WrongCredentials):
        await connection.get("/cgi-jstatus-Z")


async def test_server_error_raises_and_asks_director_again(connection, httpx_mock):
    """A 500 raises with its code, and the next request asks the director for a server again."""
    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_A})
    server_reply(httpx_mock, SERVER_A, status_code=500)
    with pytest.raises(MyenergiException) as error:
        await connection.get("/cgi-jstatus-Z")
    assert error.value.code == 500
    assert error.value.message == "SERVER_ERROR"
    assert not isinstance(error.value, WrongCredentials)

    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_B})
    server_reply(httpx_mock, SERVER_B, json={"ok": 1})
    assert await connection.get("/cgi-jstatus-Z") == {"ok": 1}


async def test_timeout_raises_and_asks_director_again(connection, httpx_mock):
    """A read timeout raises TimeoutException, then the next request follows the director's new server."""
    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_A})
    httpx_mock.add_exception(
        httpx.ReadTimeout("too slow"), url=f"https://{SERVER_A}/cgi-jstatus-Z"
    )
    with pytest.raises(TimeoutException):
        await connection.get("/cgi-jstatus-Z")

    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_B})
    server_reply(httpx_mock, SERVER_B, json={"ok": 1})
    assert await connection.get("/cgi-jstatus-Z") == {"ok": 1}


async def test_unreachable_director_keeps_the_known_server(connection, httpx_mock):
    """When the director fails after a server error, the request goes to the server already known."""
    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_A})
    server_reply(httpx_mock, SERVER_A, status_code=500)
    with pytest.raises(MyenergiException):
        await connection.get("/cgi-jstatus-Z")

    httpx_mock.add_exception(httpx.ConnectError("no route"), url=DIRECTOR)
    server_reply(httpx_mock, SERVER_A, json={"ok": 1})
    assert await connection.get("/cgi-jstatus-Z") == {"ok": 1}


@pytest.mark.parametrize(
    "answer",
    [
        {"status_code": 503},
        {"status_code": 503, "headers": {"X_MYENERGI-asn": SERVER_B}},
        {"headers": {"X_MYENERGI-asn": "evil.example"}},
        {"status_code": 200},
    ],
)
async def test_director_error_keeps_the_known_server(connection, httpx_mock, answer):
    """A director that answers with an error does not block a server that works."""
    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_A})
    server_reply(httpx_mock, SERVER_A, status_code=500)
    with pytest.raises(MyenergiException):
        await connection.get("/cgi-jstatus-Z")

    httpx_mock.add_response(url=DIRECTOR, **answer)
    server_reply(httpx_mock, SERVER_A, json={"ok": 1})
    assert await connection.get("/cgi-jstatus-Z") == {"ok": 1}
    # The director is asked again, until it names a server
    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_B})
    server_reply(httpx_mock, SERVER_B, json={"ok": 2})
    assert await connection.get("/cgi-jstatus-Z") == {"ok": 2}


async def test_connect_timeout_is_a_timeout_exception(connection, httpx_mock):
    """Any httpx timeout (not only a slow read) is reported as TimeoutException."""
    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_A})
    httpx_mock.add_exception(
        httpx.ConnectTimeout("no answer"), url=f"https://{SERVER_A}/cgi-jstatus-Z"
    )

    with pytest.raises(TimeoutException):
        await connection.get("/cgi-jstatus-Z")


async def test_connection_error_is_a_myenergi_exception_and_asks_director_again(
    connection, httpx_mock
):
    """A network error to the server is a MyenergiException, not a raw httpx error."""
    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_A})
    httpx_mock.add_exception(
        httpx.ConnectError("no route"), url=f"https://{SERVER_A}/cgi-jstatus-Z"
    )
    with pytest.raises(MyenergiException) as error:
        await connection.get("/cgi-jstatus-Z")
    assert error.value.message == "CONNECTION_ERROR"

    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_B})
    server_reply(httpx_mock, SERVER_B, json={"ok": 1})
    assert await connection.get("/cgi-jstatus-Z") == {"ok": 1}


async def test_damaged_hub_reply_is_a_myenergi_exception(connection, httpx_mock):
    """A reply that cannot be unpacked is a MyenergiException, not a raw httpx error."""
    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_A})
    httpx_mock.add_exception(
        httpx.DecodingError("not gzip"), url=f"https://{SERVER_A}/cgi-jstatus-Z"
    )
    with pytest.raises(MyenergiException) as error:
        await connection.get("/cgi-jstatus-Z")
    assert error.value.message == "CONNECTION_ERROR"


async def test_request_uses_the_configured_timeout(httpx_mock):
    """The connection passes its timeout setting on to every request."""
    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_A})
    server_reply(httpx_mock, SERVER_A, json={})
    async with httpx.AsyncClient() as client:
        connection = Connection("10000000", "pw", timeout=7, asyncClient=client)
        await connection.get("/cgi-jstatus-Z")

    assert {r.extensions["timeout"]["read"] for r in httpx_mock.get_requests()} == {7}


@pytest_asyncio.fixture(name="app_connection")
async def app_connection_fixture():
    """A connection with the app login. The AWS Cognito login is replaced."""
    with patch("pymyenergi.connection.Cognito") as cognito:
        cognito.return_value = MagicMock(access_token="token123")
        async with httpx.AsyncClient() as client:
            yield Connection(
                "10000000",
                "hub-password",
                app_email="me@example.com",
                app_password="app-password",
                asyncClient=client,
            )


async def test_app_requests_use_the_bearer_token(app_connection, httpx_mock):
    """App (OAuth) requests go to myaccount.myenergi.com with the access token."""
    httpx_mock.add_response(url="https://myaccount.myenergi.com/api/Location", json={})

    await app_connection.get("/api/Location", oauth=True)

    request = httpx_mock.get_requests()[0]
    assert request.headers["Authorization"] == "Bearer token123"


async def test_app_request_renews_an_expired_token_first(app_connection, httpx_mock):
    """An expired access token is renewed before the request, so the cloud gets the new one (#76)."""
    cognito = app_connection.oauth

    def renew():
        cognito.access_token = "renewed456"

    cognito.check_token.side_effect = renew
    httpx_mock.add_response(url="https://myaccount.myenergi.com/api/Location", json={})

    await app_connection.get("/api/Location", oauth=True)

    cognito.check_token.assert_called_once()
    request = httpx_mock.get_requests()[0]
    assert request.headers["Authorization"] == "Bearer renewed456"


async def test_token_check_does_not_block_the_event_loop(app_connection, httpx_mock):
    """Renewing a token is a blocking AWS call, so it runs in a worker thread."""
    threads = []
    app_connection.oauth.check_token.side_effect = lambda: threads.append(
        threading.get_ident()
    )
    httpx_mock.add_response(url="https://myaccount.myenergi.com/api/Location", json={})

    await app_connection.get("/api/Location", oauth=True)

    assert threads
    assert threads[0] != threading.get_ident()


LOCATION = "https://myaccount.myenergi.com/api/Location"


@pytest.fixture(name="sleeps")
def sleeps_fixture():
    """Record the waits between retries instead of sleeping."""
    waits = []

    async def record(seconds):
        waits.append(seconds)

    with patch("pymyenergi.connection._pause", new=record):
        yield waits


async def test_rejected_token_is_renewed_and_the_request_repeated(
    app_connection, httpx_mock
):
    """A 401 renews the token once and repeats the request with the new one."""
    cognito = app_connection.oauth
    cognito.renew_access_token.side_effect = lambda: setattr(
        cognito, "access_token", "renewed456"
    )
    httpx_mock.add_response(url=LOCATION, status_code=401)
    httpx_mock.add_response(url=LOCATION, json={"ok": True})

    assert await app_connection.get("/api/Location", oauth=True) == {"ok": True}

    cognito.renew_access_token.assert_called_once()
    tokens = [r.headers["Authorization"] for r in httpx_mock.get_requests()]
    assert tokens == ["Bearer token123", "Bearer renewed456"]


async def test_a_second_401_is_wrong_credentials(app_connection, httpx_mock):
    """If the renewed token is refused too, the login is wrong: stop after two requests."""
    httpx_mock.add_response(url=LOCATION, status_code=401)
    httpx_mock.add_response(url=LOCATION, status_code=401)

    with pytest.raises(WrongAppCredentials):
        await app_connection.get("/api/Location", oauth=True)

    assert len(httpx_mock.get_requests()) == 2


async def test_refused_renewal_is_wrong_credentials(app_connection, httpx_mock):
    """AWS refusing the renewal and then the password means the user must act."""
    refused = ClientError({"Error": {"Code": "NotAuthorizedException"}}, "InitiateAuth")
    app_connection.oauth.check_token.side_effect = refused
    app_connection.oauth.authenticate.side_effect = refused

    with pytest.raises(WrongAppCredentials):
        await app_connection.get("/api/Location", oauth=True)

    assert httpx_mock.get_requests() == []


async def test_refused_renewal_signs_in_again(app_connection, httpx_mock):
    """An expired login (Cognito refresh token) is replaced without bothering the user."""
    refused = ClientError({"Error": {"Code": "NotAuthorizedException"}}, "InitiateAuth")
    app_connection.oauth.check_token.side_effect = refused
    app_connection.oauth.access_token = "new-token"
    httpx_mock.add_response(url="https://myaccount.myenergi.com/api/Location", json={})

    await app_connection.get("/api/Location", oauth=True)

    request = httpx_mock.get_requests()[0]
    assert request.headers["Authorization"] == "Bearer new-token"
    assert app_connection.oauth.authenticate.call_count == 2


async def test_new_signing_keys_sign_in_again(app_connection, httpx_mock):
    """A token signed with a new key is not refused until the program restarts."""
    # pycognito keeps the old keys, and takes the first of an empty list
    app_connection.oauth.check_token.side_effect = IndexError("list index out of range")
    app_connection.oauth.access_token = "new-token"
    httpx_mock.add_response(url="https://myaccount.myenergi.com/api/Location", json={})

    await app_connection.get("/api/Location", oauth=True)

    request = httpx_mock.get_requests()[0]
    assert request.headers["Authorization"] == "Bearer new-token"
    assert app_connection.oauth.authenticate.call_count == 2


async def test_renewal_failing_for_another_reason_is_a_myenergi_error(
    app_connection, httpx_mock
):
    """Any other AWS error is reported as MyenergiException, not as a raw boto error."""
    broken = ClientError({"Error": {"Code": "InternalErrorException"}}, "InitiateAuth")
    app_connection.oauth.check_token.side_effect = broken

    with pytest.raises(MyenergiException) as error:
        await app_connection.get("/api/Location", oauth=True)

    assert not isinstance(error.value, WrongCredentials)


async def test_get_is_retried_with_growing_waits(app_connection, httpx_mock, sleeps):
    """Server errors on a read are retried with a doubling wait, up to 3 requests."""
    httpx_mock.add_response(url=LOCATION, status_code=503)
    httpx_mock.add_response(url=LOCATION, status_code=503)
    httpx_mock.add_response(url=LOCATION, json={"ok": True})

    assert await app_connection.get("/api/Location", oauth=True) == {"ok": True}

    assert len(httpx_mock.get_requests()) == 3
    assert len(sleeps) == 2
    assert 0.5 <= sleeps[0] <= 1.5  # 1 s with jitter
    assert 1 <= sleeps[1] <= 3  # 2 s with jitter


async def test_get_gives_up_after_three_requests(app_connection, httpx_mock, sleeps):
    """A server that stays down is reported after the third try, not retried forever."""
    for _ in range(3):
        httpx_mock.add_response(url=LOCATION, status_code=503)

    with pytest.raises(MyenergiException) as error:
        await app_connection.get("/api/Location", oauth=True)

    assert error.value.message == "SERVICE_MAINTENANCE"
    assert len(httpx_mock.get_requests()) == 3


async def test_token_renewal_does_not_use_up_a_retry(
    app_connection, httpx_mock, sleeps
):
    """A 401 on the last try still gets its renewal and one more request."""
    httpx_mock.add_response(url=LOCATION, status_code=503)
    httpx_mock.add_response(url=LOCATION, status_code=503)
    httpx_mock.add_response(url=LOCATION, status_code=401)
    httpx_mock.add_response(url=LOCATION, json={"ok": True})

    assert await app_connection.get("/api/Location", oauth=True) == {"ok": True}


async def test_get_is_retried_after_a_timeout(app_connection, httpx_mock, sleeps):
    """A read that times out is tried again."""
    httpx_mock.add_exception(httpx.ReadTimeout("slow"), url=LOCATION)
    httpx_mock.add_response(url=LOCATION, json={"ok": True})

    assert await app_connection.get("/api/Location", oauth=True) == {"ok": True}


async def test_timeout_every_time_raises_timeout_exception(
    app_connection, httpx_mock, sleeps
):
    """Three timeouts in a row end as TimeoutException."""
    for _ in range(3):
        httpx_mock.add_exception(httpx.ReadTimeout("slow"), url=LOCATION)

    with pytest.raises(TimeoutException):
        await app_connection.get("/api/Location", oauth=True)


async def test_command_is_not_repeated_after_a_server_error(
    app_connection, httpx_mock, sleeps
):
    """A command (PUT) that got a 503 may have run, so it is not sent twice."""
    httpx_mock.add_response(url=LOCATION, status_code=503)

    with pytest.raises(MyenergiException):
        await app_connection.put("/api/Location", {"x": 1}, oauth=True)

    assert len(httpx_mock.get_requests()) == 1
    assert sleeps == []


async def test_too_many_requests_waits_as_told(app_connection, httpx_mock, sleeps):
    """A 429 on a read is repeated after the Retry-After wait."""
    httpx_mock.add_response(url=LOCATION, status_code=429, headers={"Retry-After": "7"})
    httpx_mock.add_response(url=LOCATION, json={"ok": True})

    assert await app_connection.get("/api/Location", oauth=True) == {"ok": True}

    assert sleeps == [7]


async def test_too_many_requests_on_a_command_is_not_repeated(
    app_connection, httpx_mock, sleeps
):
    """The API is undocumented, so a 429 on a command (PUT) may have changed something: send it once."""
    httpx_mock.add_response(url=LOCATION, status_code=429, headers={"Retry-After": "7"})

    with pytest.raises(MyenergiException):
        await app_connection.put("/api/Location", {"x": 1}, oauth=True)

    assert len(httpx_mock.get_requests()) == 1
    assert sleeps == []


TRPC = "https://app-api.s18.myenergi.net/device.userDeviceSettings.getSettings"
TRPC_SET = "https://app-api.s18.myenergi.net/device.userDeviceSettings.setSettings"
TRPC_REPLY = {"result": {"data": {"config": {"exportMargin": 150}}}}


async def test_trpc_get_sends_compact_input_and_returns_the_data(
    app_connection, httpx_mock
):
    """A tRPC read puts the payload in the `input` query (no spaces) and unwraps result.data."""
    httpx_mock.add_response(url=re.compile(TRPC + ".*"), json=TRPC_REPLY)

    data = await app_connection.trpc_get(
        "device.userDeviceSettings.getSettings", {"deviceSerialNo": "1"}
    )

    assert data == {"config": {"exportMargin": 150}}
    request = httpx_mock.get_requests()[0]
    assert request.headers["Authorization"] == "Bearer token123"
    assert request.url.params["input"] == '{"deviceSerialNo":"1"}'


async def test_trpc_get_is_retried_after_a_server_error(
    app_connection, httpx_mock, sleeps
):
    """tRPC reads get the same retries as other app requests."""
    httpx_mock.add_response(url=re.compile(TRPC + ".*"), status_code=503)
    httpx_mock.add_response(url=re.compile(TRPC + ".*"), json=TRPC_REPLY)

    data = await app_connection.trpc_get(
        "device.userDeviceSettings.getSettings", {"deviceSerialNo": "1"}
    )

    assert data == {"config": {"exportMargin": 150}}
    assert len(sleeps) == 1


async def test_trpc_post_sends_json_and_is_not_repeated_after_a_server_error(
    app_connection, httpx_mock, sleeps
):
    """A tRPC write is a command: it sends a JSON body and is not sent twice after a 503."""
    httpx_mock.add_response(url=TRPC_SET, status_code=503)

    with pytest.raises(MyenergiException):
        await app_connection.trpc_post(
            "device.userDeviceSettings.setSettings", {"config": {"exportMargin": 100}}
        )

    requests = httpx_mock.get_requests()
    assert len(requests) == 1
    assert json.loads(requests[0].content) == {"config": {"exportMargin": 100}}


async def test_trpc_without_app_login_does_nothing(connection, httpx_mock):
    """Without an app login nothing is sent and the caller gets None."""
    assert await connection.trpc_get("x.y", {}) is None
    assert httpx_mock.get_requests() == []


async def test_guest_location_adds_invitation_id(app_connection, httpx_mock):
    """For a guest location, later app requests carry the invitation id."""
    httpx_mock.add_response(
        url="https://myaccount.myenergi.com/api/Location",
        json={
            "content": [
                {"isGuestLocation": True, "invitationData": {"invitationId": "inv1"}}
            ]
        },
    )
    httpx_mock.add_response(
        url="https://myaccount.myenergi.com/api/Location?invitationId=inv1", json={}
    )
    httpx_mock.add_response(
        url="https://myaccount.myenergi.com/api/X?a=1&invitationId=inv1", json={}
    )

    await app_connection.discoverLocations()
    await app_connection.get("/api/Location", oauth=True)
    await app_connection.get("/api/X?a=1", oauth=True)

    assert app_connection.invitation_id == "inv1"


async def test_account_without_locations_is_no_guest(app_connection, httpx_mock):
    """An empty list is a valid answer: no invitation id, and no second question."""
    httpx_mock.add_response(
        url="https://myaccount.myenergi.com/api/Location", json={"content": []}
    )

    await app_connection.discoverLocations()
    await app_connection.find_location()

    assert app_connection.invitation_id == ""


# The server name in the reply is used as a host that receives the Digest login.
# Only myenergi hosts may be used, so a bad or tampered reply cannot send the
# hub password somewhere else.
NOT_A_MYENERGI_HOST = [
    "evil.example",
    "myenergi.net.evil.example",
    "s18.myenergi.net.evil.example",
    "notmyenergi.net",
    "evil.example/s18.myenergi.net",
    "https://s18.myenergi.net",
    "s18.myenergi.net:8080",
    "s18.myenergi.net/path",
    "user@s18.myenergi.net",
    "192.168.1.10",
    "myenergi.net",
]


@pytest.mark.parametrize("host", NOT_A_MYENERGI_HOST)
async def test_director_naming_another_host_is_refused(connection, httpx_mock, host):
    """A director reply naming a host outside myenergi.net raises, and no login is sent there."""
    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": host})

    with pytest.raises(MyenergiException) as error:
        await connection.get("/cgi-jstatus-Z")

    assert error.value.message == "INVALID_SERVER_NAME"
    assert urls(httpx_mock) == [DIRECTOR]


async def test_server_naming_another_host_is_refused(connection, httpx_mock):
    """A server reply naming another host is not remembered; the director is asked again."""
    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_A})
    server_reply(httpx_mock, SERVER_A, headers={"X_MYENERGI-asn": "evil.example"})
    with pytest.raises(MyenergiException) as error:
        await connection.get("/cgi-jstatus-Z")
    assert error.value.message == "INVALID_SERVER_NAME"

    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_B})
    server_reply(httpx_mock, SERVER_B, json={"ok": 1})
    assert await connection.get("/cgi-jstatus-Z") == {"ok": 1}
    assert not any("evil.example" in url for url in urls(httpx_mock))


@pytest.mark.parametrize(
    "host", ["s18.myenergi.net", "S18.MyEnergi.net", "s5.myenergi.net"]
)
async def test_myenergi_hosts_are_accepted(connection, httpx_mock, host):
    """Server names under myenergi.net (any case) are used as before."""
    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": host})
    httpx_mock.add_response(
        url=f"https://{host}/cgi-jstatus-Z",
        headers={"X_MYENERGI-asn": host},
        json={"ok": 1},
    )

    assert await connection.get("/cgi-jstatus-Z") == {"ok": 1}


DIRECTOR_ERRORS = [
    (404, "NOT_FOUND"),
    (429, "TOO_MANY_REQUESTS"),
    (500, "SERVER_ERROR"),
    (503, "SERVICE_MAINTENANCE"),
    (504, "UPSTREAM_TIMEOUT"),
]


@pytest.mark.parametrize(("status", "message"), DIRECTOR_ERRORS)
async def test_director_error_with_a_server_name_is_raised(
    connection, httpx_mock, status, message
):
    """A director error is raised even when it names a server, and the server is not used."""
    httpx_mock.add_response(
        url=DIRECTOR, status_code=status, headers={"X_MYENERGI-asn": SERVER_A}
    )

    with pytest.raises(MyenergiException) as error:
        await connection.get("/cgi-jstatus-Z")

    assert error.value.message == message
    assert urls(httpx_mock) == [DIRECTOR]


async def test_director_error_is_followed_by_a_new_director_request(
    connection, httpx_mock
):
    """After a director error the next request asks the director again."""
    httpx_mock.add_response(
        url=DIRECTOR, status_code=500, headers={"X_MYENERGI-asn": SERVER_A}
    )
    with pytest.raises(MyenergiException):
        await connection.get("/cgi-jstatus-Z")

    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_A})
    server_reply(httpx_mock, SERVER_A, json={"ok": 1})
    assert await connection.get("/cgi-jstatus-Z") == {"ok": 1}


async def test_unreachable_director_on_first_request_raises_a_library_error(
    connection, httpx_mock
):
    """With no server known yet, an unreachable director raises MyenergiException, not TypeError."""
    httpx_mock.add_exception(httpx.ConnectError("no route"), url=DIRECTOR)

    with pytest.raises(MyenergiException) as error:
        await connection.get("/cgi-jstatus-Z")

    assert error.value.message == "DIRECTOR_UNREACHABLE"

    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_A})
    server_reply(httpx_mock, SERVER_A, json={"ok": 1})
    assert await connection.get("/cgi-jstatus-Z") == {"ok": 1}


async def test_unreachable_director_is_left_to_the_caller_to_report(
    connection, httpx_mock, caplog
):
    """The caller gets an exception, so the library does not also log an error each time."""
    httpx_mock.add_exception(httpx.ConnectError("no route"), url=DIRECTOR)

    with pytest.raises(MyenergiException):
        await connection.get("/cgi-jstatus-Z")

    assert [r for r in caplog.records if r.levelno > logging.DEBUG] == []


async def test_discover_hubs_remembers_the_first_hub_id(app_connection, httpx_mock):
    """The hub id of the account is looked up once; tariff calls need it."""
    httpx_mock.add_response(
        url="https://myaccount.myenergi.com/api/Product/UserHubsAndDevices",
        json={
            "content": {"hubs": [{"hub": {"id": "hub-1"}}, {"hub": {"id": "hub-2"}}]}
        },
    )

    await app_connection.discoverHubs()

    assert app_connection.hub_id == "hub-1"


async def test_each_connection_gets_its_own_http_client():
    """Without a client passed in, every Connection makes its own; one is not shared at import."""
    first = Connection("10000000", "key")
    second = Connection("10000001", "key")

    assert first.asyncClient is not second.asyncClient
    await first.asyncClient.aclose()
    await second.asyncClient.aclose()


async def test_a_client_passed_in_is_used(connection):
    """A caller (Home Assistant) can pass its own client, which is then used as is."""
    assert isinstance(connection.asyncClient, httpx.AsyncClient)
    other = httpx.AsyncClient()
    try:
        assert Connection("1", "k", asyncClient=other).asyncClient is other
    finally:
        await other.aclose()


async def test_app_login_failure_is_still_wrong_credentials(app_connection):
    """Callers that catch WrongCredentials keep working: the app error is a subclass."""
    refused = ClientError({"Error": {"Code": "NotAuthorizedException"}}, "InitiateAuth")
    app_connection.oauth.check_token.side_effect = refused
    app_connection.oauth.authenticate.side_effect = refused

    with pytest.raises(WrongCredentials):
        await app_connection.get("/api/Location", oauth=True)


async def test_hub_login_failure_is_not_an_app_login_failure(connection, httpx_mock):
    """A refused hub (API key) login is WrongCredentials only, so callers can tell the two apart."""
    httpx_mock.add_response(
        url=DIRECTOR, status_code=401, headers={"X_MYENERGI-asn": SERVER_A}
    )
    server_reply(httpx_mock, SERVER_A, status_code=401)

    with pytest.raises(WrongCredentials) as error:
        await connection.get("/cgi-jstatus-Z")

    assert not isinstance(error.value, WrongAppCredentials)


@pytest.mark.parametrize(
    "failure",
    [
        httpx.ConnectError("refused"),
        httpx.DecodingError("not gzip"),
        httpx.TooManyRedirects("loop"),
    ],
)
async def test_app_request_wraps_an_httpx_error(app_connection, httpx_mock, failure):
    """A refused connection or damaged reply of the app API is a MyenergiException."""
    httpx_mock.add_exception(failure)

    with pytest.raises(MyenergiException):
        await app_connection.trpc_get(
            "device.userDeviceSettings.getSettings", {"deviceSerialNo": "1"}
        )

    assert len(httpx_mock.get_requests()) == 1


async def test_app_request_wraps_a_reply_that_is_not_json(app_connection, httpx_mock):
    """A 200 reply with an HTML body is a MyenergiException, not a JSONDecodeError."""
    httpx_mock.add_response(url=re.compile(TRPC + ".*"), text="<html>oops</html>")

    with pytest.raises(MyenergiException):
        await app_connection.trpc_get(
            "device.userDeviceSettings.getSettings", {"deviceSerialNo": "1"}
        )


@pytest.mark.parametrize("reply", [{}, {"result": {}}, {"error": {"message": "x"}}, []])
async def test_trpc_wraps_a_reply_of_the_wrong_shape(app_connection, httpx_mock, reply):
    """A tRPC reply without result.data (an error object, say) is a MyenergiException, not a KeyError."""
    httpx_mock.add_response(url=re.compile(TRPC + ".*"), json=reply)

    with pytest.raises(MyenergiException):
        await app_connection.trpc_get(
            "device.userDeviceSettings.getSettings", {"deviceSerialNo": "1"}
        )


def connection_with_login_error(error):
    """Make a connection whose AWS Cognito login fails with the given error."""
    with patch("pymyenergi.connection.Cognito") as cognito:
        cognito.return_value.authenticate.side_effect = error
        return Connection(
            "10000000", "hub-password", app_email="me@example.com", app_password="x"
        )


@pytest.mark.parametrize("code", ["NotAuthorizedException", "UserNotFoundException"])
async def test_refused_app_login_is_wrong_app_credentials(code):
    """A wrong app email or password raises WrongAppCredentials, not a raw boto error."""
    refused = ClientError({"Error": {"Code": code}}, "InitiateAuth")

    with pytest.raises(WrongAppCredentials):
        connection_with_login_error(refused)


async def test_app_login_failing_for_another_reason_is_a_myenergi_error():
    """Any other AWS error at login is a MyenergiException, not a login refusal."""
    broken = ClientError({"Error": {"Code": "InternalErrorException"}}, "InitiateAuth")

    with pytest.raises(MyenergiException) as error:
        connection_with_login_error(broken)

    assert not isinstance(error.value, WrongCredentials)


@pytest.mark.parametrize(
    "failure",
    [
        EndpointConnectionError(endpoint_url="x"),
        # pycognito reads the signing keys with requests
        requests.exceptions.ConnectionError("no route"),
        requests.exceptions.ReadTimeout("no answer"),
    ],
)
async def test_app_login_network_failure_is_a_myenergi_error(failure):
    """A network error at login is a MyenergiException, whoever raised it."""
    with pytest.raises(MyenergiException) as error:
        connection_with_login_error(failure)

    assert not isinstance(error.value, WrongCredentials)


async def test_hub_reply_that_is_not_json_is_a_myenergi_error(connection, httpx_mock):
    """A 200 reply with a body that is not JSON raises MyenergiException, not ValueError."""
    httpx_mock.add_response(url=DIRECTOR, headers={"X_MYENERGI-asn": SERVER_A})
    server_reply(httpx_mock, SERVER_A, content=b"<html>maintenance</html>")

    with pytest.raises(MyenergiException):
        await connection.get("/cgi-jstatus-Z")


def lazy_connection(cognito, **kwargs):
    """Make a connection that signs in to the app only when first needed."""
    return Connection(
        "10000000",
        "hub-password",
        app_email="me@example.com",
        app_password="x",
        lazy_app_login=True,
        **kwargs,
    )


async def test_lazy_app_login_signs_in_on_first_use():
    """With lazy_app_login, creating a connection does not sign in."""
    with patch("pymyenergi.connection.Cognito") as cognito:
        cognito.return_value.access_token = "token"
        connection = lazy_connection(cognito)
        cognito.assert_not_called()

        connection.checkAndUpdateToken()

    cognito.return_value.authenticate.assert_called_once_with(password="x")
    assert connection.oauth_headers == {"Authorization": "Bearer token"}


async def test_lazy_app_login_is_tried_again_after_a_failure():
    """A failed lazy sign-in raises a library error and the next use tries again."""
    offline = EndpointConnectionError(endpoint_url="x")
    with patch("pymyenergi.connection.Cognito") as cognito:
        cognito.return_value.access_token = "token"
        cognito.return_value.authenticate.side_effect = [offline, None]
        connection = lazy_connection(cognito)

        with pytest.raises(MyenergiException):
            connection.checkAndUpdateToken()
        connection.checkAndUpdateToken()

    assert cognito.return_value.authenticate.call_count == 2


@pytest.mark.parametrize(
    "refusal",
    [
        *(
            ClientError({"Error": {"Code": code}}, "InitiateAuth")
            for code in (
                "NotAuthorizedException",
                "UserNotFoundException",
                "PasswordResetRequiredException",
                "UserNotConfirmedException",
            )
        ),
        ForceChangePasswordException("change it"),
        SMSMFAChallengeException("code sent", {}),
    ],
    ids=lambda error: type(error).__name__,
)
async def test_refused_lazy_app_login_is_not_tried_again(refusal):
    """A refused password is sent once, so polling cannot lock the account."""
    with patch("pymyenergi.connection.Cognito") as cognito:
        cognito.return_value.authenticate.side_effect = refusal
        connection = lazy_connection(cognito)

        for _ in range(2):
            with pytest.raises(WrongAppCredentials):
                connection.checkAndUpdateToken()

    cognito.return_value.authenticate.assert_called_once()


def overlapping_calls():
    """A fake slow AWS call that records how many threads are inside it at once."""
    seen = {"now": 0, "most": 0, "calls": 0}
    guard = threading.Lock()
    overlapped = threading.Event()

    def call(*args, **kwargs):
        with guard:
            seen["calls"] += 1
            seen["now"] += 1
            seen["most"] = max(seen["most"], seen["now"])
            if seen["now"] > 1:
                overlapped.set()
        # Hold the call open until a second one gets in; with a lock none does
        overlapped.wait(timeout=1)
        with guard:
            seen["now"] -= 1

    return call, seen


async def test_concurrent_first_requests_sign_in_once():
    """Requests that need the first sign-in at the same time share one sign-in."""
    call, seen = overlapping_calls()
    with patch("pymyenergi.connection.Cognito") as cognito:
        cognito.return_value.access_token = "token"
        cognito.return_value.authenticate.side_effect = call
        connection = lazy_connection(cognito)

        await asyncio.gather(
            asyncio.to_thread(connection.checkAndUpdateToken),
            asyncio.to_thread(connection.checkAndUpdateToken),
        )

    assert seen["calls"] == 1


async def test_token_checks_and_renewals_do_not_overlap():
    """The Cognito object is used by one thread at a time."""
    call, seen = overlapping_calls()
    with patch("pymyenergi.connection.Cognito") as cognito:
        cognito.return_value.access_token = "token"
        cognito.return_value.check_token.side_effect = call
        cognito.return_value.renew_access_token.side_effect = call
        connection = lazy_connection(cognito)
        connection.checkAndUpdateToken()

        await asyncio.gather(
            asyncio.to_thread(connection.checkAndUpdateToken),
            asyncio.to_thread(connection.checkAndUpdateToken, True),
        )

    assert seen["calls"] == 2
    assert seen["most"] == 1


async def test_debug_log_hides_query_values(app_connection, httpx_mock, caplog):
    """Guest invitation ids and serial numbers in the query never reach our log."""
    httpx_mock.add_response(json={"ok": True})
    app_connection.invitation_id = "secret-invite"
    caplog.set_level("DEBUG", logger="pymyenergi")

    await app_connection.get("/api/AccountAccess/LibbiMode?serialNo=123", oauth=True)

    ours = "\n".join(
        r.getMessage() for r in caplog.records if r.name.startswith("pymyenergi")
    )
    assert "LibbiMode?serialNo=***&invitationId=***" in ours
    assert "secret-invite" not in ours
    assert "123" not in ours


ODD_DISCOVERY_REPLIES = [
    pytest.param({}, id="no-content"),
    pytest.param({"content": None}, id="content-null"),
    pytest.param({"content": [{}]}, id="no-fields"),
    pytest.param({"status": False, "content": {"hubs": []}}, id="no-hubs"),
    pytest.param({"status": False, "content": []}, id="refused"),
]


@pytest.mark.parametrize("method", ["discoverLocations", "discoverHubs"])
@pytest.mark.parametrize("reply", ODD_DISCOVERY_REPLIES)
async def test_odd_discovery_reply_is_a_myenergi_error(
    app_connection, httpx_mock, method, reply
):
    """A reply without the expected location or hub is a library error, not a KeyError."""
    httpx_mock.add_response(json=reply)

    with pytest.raises(MyenergiException, match="Unexpected response"):
        await getattr(app_connection, method)()


async def test_hub_discovery_reply_with_an_empty_list_is_an_error(
    app_connection, httpx_mock
):
    """Only the locations are a list; for the hubs a list is an unexpected reply."""
    httpx_mock.add_response(json={"content": []})

    with pytest.raises(MyenergiException, match="Unexpected response"):
        await app_connection.discoverHubs()


@pytest.mark.parametrize(
    ("email", "password", "expected"),
    [(None, None, False), ("me@example.com", "", False), ("me@example.com", "x", True)],
)
async def test_has_app_login_needs_email_and_password(email, password, expected):
    """Half an app login counts as none."""
    conn = Connection(
        "10000000", "key", app_email=email, app_password=password, lazy_app_login=True
    )

    assert conn.has_app_login is expected


async def test_an_exception_without_a_code_has_none():
    """Callers can read `code` of every library exception."""
    assert WrongCredentials().code is None
