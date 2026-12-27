"""The Hub signs in and finds the location of a guest account by itself."""

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
import pytest_asyncio
from botocore.exceptions import ClientError

from pymyenergi.connection import Connection
from pymyenergi.exceptions import MyenergiException
from pymyenergi.exceptions import WrongAppCredentials
from pymyenergi.hub import Hub

pytestmark = pytest.mark.asyncio

SERVER = "https://myaccount.myenergi.com"
HUBS_URL = f"{SERVER}/api/AccountAccess/Hubs"
HUBS = {"content": {"hubs": [{"hubId": 1}]}}
GUEST = {"isGuestLocation": True, "invitationData": {"invitationId": "inv1"}}
OWNER = {"isGuestLocation": False}


@pytest.fixture(name="cognito")
def cognito_fixture():
    """The AWS sign-in, replaced by one that works."""
    with patch("pymyenergi.connection.Cognito") as cognito:
        cognito.return_value = MagicMock(access_token="token123")
        yield cognito.return_value


@pytest_asyncio.fixture(name="hub")
async def hub_fixture(cognito):
    """A hub on a connection that has not signed in yet."""
    connection = Connection(
        "10000000",
        "hub-password",
        app_email="me@example.com",
        app_password="app-password",
        lazy_app_login=True,
    )
    yield Hub(connection)
    await connection.close()


@pytest.mark.parametrize(
    ("location", "hubs_url"),
    [(OWNER, HUBS_URL), (GUEST, f"{HUBS_URL}?invitationId=inv1")],
    ids=["owner", "guest"],
)
async def test_first_read_signs_in_and_finds_the_location(
    hub, cognito, httpx_mock, location, hubs_url
):
    """No login steps are needed before a read, and the location is asked for once."""
    httpx_mock.add_response(url=f"{SERVER}/api/Location", json={"content": [location]})
    httpx_mock.add_response(url=hubs_url, json=HUBS, is_reusable=True)

    assert await hub.account_hubs() == [{"hubId": 1}]
    assert await hub.account_hubs() == [{"hubId": 1}]

    cognito.authenticate.assert_called_once_with(password="app-password")


async def test_a_failed_location_is_asked_for_again(hub, httpx_mock):
    """Without the location a guest gets errors, so the read fails and the next one retries."""
    httpx_mock.add_response(url=f"{SERVER}/api/Location", status_code=404)
    httpx_mock.add_response(url=f"{SERVER}/api/Location", json={"content": [GUEST]})
    httpx_mock.add_response(url=f"{HUBS_URL}?invitationId=inv1", json=HUBS)

    with pytest.raises(MyenergiException):
        await hub.account_hubs()

    assert await hub.account_hubs() == [{"hubId": 1}]


async def test_an_account_without_locations_is_no_guest(hub, httpx_mock):
    """Its hubs are read without an invitation, and the location is asked for once."""
    httpx_mock.add_response(url=f"{SERVER}/api/Location", json={"content": []})
    httpx_mock.add_response(url=HUBS_URL, json=HUBS, is_reusable=True)

    assert await hub.account_hubs() == [{"hubId": 1}]
    assert await hub.account_hubs() == [{"hubId": 1}]


async def test_an_invitation_that_the_caller_chose_is_kept(hub, httpx_mock):
    """A guest of two locations can pick one, and nothing looks for another."""
    hub._connection.invitation_id = "inv2"
    httpx_mock.add_response(url=f"{HUBS_URL}?invitationId=inv2", json=HUBS)

    assert await hub.account_hubs() == [{"hubId": 1}]


async def test_without_an_app_login_no_location_is_asked_for(httpx_mock):
    """A connection with only the hub login never calls the app server."""
    connection = Connection("10000000", "hub-password")

    await connection.find_location()

    assert httpx_mock.get_requests() == []
    await connection.close()


async def test_an_unreadable_location_fails_the_read(hub, httpx_mock):
    """Going on without it would send a guest's request as if it were the owner's."""
    httpx_mock.add_response(url=f"{SERVER}/api/Location", json={"content": None})

    with pytest.raises(MyenergiException, match="Unexpected response"):
        await hub.account_hubs()


async def test_a_location_found_before_is_not_asked_for_again(hub, httpx_mock):
    """Callers that find the location themselves see no extra request."""
    httpx_mock.add_response(url=f"{SERVER}/api/Location", json={"content": [OWNER]})
    httpx_mock.add_response(url=HUBS_URL, json=HUBS)

    await hub._connection.discoverLocations()

    assert await hub.account_hubs() == [{"hubId": 1}]


async def test_the_list_of_locations_needs_no_location(hub, httpx_mock):
    """Reading the locations is one request, also for an account that has none."""
    httpx_mock.add_response(url=f"{SERVER}/api/Location", json={"content": []})

    assert await hub.locations() == []


async def test_a_guest_tariff_is_read_without_login_steps(hub, httpx_mock):
    """The hub id, provider and prices of a guest are all asked for as a guest."""
    guest = "invitationId=inv1"
    replies = {
        "/api/Location": [GUEST],
        f"/api/Product/UserHubsAndDevices?{guest}": {"hubs": [{"hub": {"id": 7}}]},
        f"/api/AccountAccess/Hubs/EnergyProvider?hubId=7&{guest}": {"tariffName": "Go"},
        f"/api/EnergySetup/GetDualTariffEnergyPrices?hubId=7&{guest}": [],
    }
    for url, content in replies.items():
        httpx_mock.add_response(url=SERVER + url, json={"content": content})

    await hub.refresh_tariff()

    assert hub.energy_provider == {"tariffName": "Go"}


async def test_a_refused_app_password_is_sent_once(hub, cognito):
    """Reading again after a refusal does not send the password again."""
    cognito.authenticate.side_effect = ClientError(
        {"Error": {"Code": "NotAuthorizedException"}}, "InitiateAuth"
    )

    for _ in range(2):
        with pytest.raises(WrongAppCredentials):
            await hub.account_hubs()

    cognito.authenticate.assert_called_once()
