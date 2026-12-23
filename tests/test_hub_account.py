"""Raw account API calls on the Hub: what is requested and what comes back."""

from unittest.mock import AsyncMock

import pytest

from pymyenergi.exceptions import MyenergiException
from pymyenergi.hub import Hub

pytestmark = pytest.mark.asyncio


class MockConnection:
    def __init__(self, reply=None, invitation_id=""):
        self.invitation_id = invitation_id
        self.get = AsyncMock(return_value=reply)
        self.put = AsyncMock(return_value={"status": True})
        self.post = AsyncMock(return_value={"status": True})


@pytest.mark.parametrize(
    ("method", "args", "url", "content", "expected"),
    [
        (
            "account_hubs",
            (),
            "/api/AccountAccess/Hubs",
            {"hubs": [{"hubId": 1}]},
            [{"hubId": 1}],
        ),
        ("locations", (), "/api/Location", [{"id": 1}], [{"id": 1}]),
        (
            "energy_providers",
            ("NL",),
            "/api/EnergySetup/GetEnergyProviders?countryCode=NL",
            [{"guid": "a"}],
            [{"guid": "a"}],
        ),
        (
            "current_provider",
            (7,),
            "/api/AccountAccess/Hubs/EnergyProvider?hubId=7",
            {"tariffName": "Go"},
            {"tariffName": "Go"},
        ),
        (
            "price_schedules",
            (7,),
            "/api/EnergySetup/GetDualTariffEnergyPrices?hubId=7&invitationId",
            None,
            [],
        ),
    ],
)
async def test_read_returns_the_content(method, args, url, content, expected):
    """Each read asks its own address and returns the reply's content."""
    connection = MockConnection({"content": content})

    assert await getattr(Hub(connection), method)(*args) == expected
    connection.get.assert_awaited_once_with(url, oauth=True)


async def test_error_reply_raises():
    """An error object instead of content is an error, not an empty result."""
    connection = MockConnection({"status": False, "statustext": "nope"})

    with pytest.raises(MyenergiException):
        await Hub(connection).locations()


async def test_guest_leaves_the_invitation_to_the_connection():
    """A guest location's invitation is added by the connection, not twice."""
    connection = MockConnection({"content": []}, invitation_id="abc")

    await Hub(connection).price_schedules(7)

    connection.get.assert_awaited_once_with(
        "/api/EnergySetup/GetDualTariffEnergyPrices?hubId=7", oauth=True
    )


async def test_save_price_schedules_sends_them_unchanged():
    """The schedules are posted as given and the server's answer is returned."""
    connection = MockConnection()
    schedules = [{"days": [0], "energySetupId": "s", "tariffs": []}]

    assert await Hub(connection).save_price_schedules(schedules) == {"status": True}
    connection.post.assert_awaited_once_with(
        "/api/EnergySetup/SaveDualTariffEnergyPrices?invitationId",
        data=schedules,
        oauth=True,
    )


async def test_save_location_sends_address_and_energy_setup():
    """Supplier and tariff are saved by writing the location back."""
    connection = MockConnection()

    await Hub(connection).save_location({"id": "a"}, {"id": "s"})

    connection.put.assert_awaited_once_with(
        "/api/Location?invitationId",
        data={"address": {"id": "a"}, "energySetup": {"id": "s"}},
        oauth=True,
    )
