"""Raw account API calls on the Hub: what is requested and what comes back."""

from datetime import date
from unittest.mock import AsyncMock

import pytest

from pymyenergi.exceptions import MyenergiException
from pymyenergi.hub import Hub

pytestmark = pytest.mark.asyncio


class MockConnection:
    def __init__(self, reply=None, invitation_id=""):
        self.invitation_id = invitation_id
        self.find_location = AsyncMock()
        self.get = AsyncMock(return_value=reply)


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
        (
            "hubs_and_devices",
            (),
            "/api/Product/UserHubsAndDevices",
            {"hubs": [{"hub": {"id": "hub-1"}}]},
            [{"hub": {"id": "hub-1"}}],
        ),
        (
            "libbi_components",
            ("12345678",),
            "/api/AccountAccess/LibbiComponents?serialNo=12345678",
            {"12345678": {"battery": {"serialNumber": "B1"}}},
            {"12345678": {"battery": {"serialNumber": "B1"}}},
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
            "/api/EnergySetup/GetDualTariffEnergyPrices?hubId=7",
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


@pytest.mark.parametrize(
    "reply",
    [
        {"status": False, "statustext": "nope"},
        {"status": False, "message": "no access", "content": None},
        {"status": False, "message": "no access", "content": []},
    ],
)
async def test_error_reply_raises(reply):
    """A refused read is an error, not an empty result."""
    connection = MockConnection(reply)

    with pytest.raises(MyenergiException):
        await Hub(connection).locations()


async def test_guest_leaves_the_invitation_to_the_connection():
    """A guest location's invitation is added by the connection, not twice."""
    connection = MockConnection({"content": []}, invitation_id="abc")

    await Hub(connection).price_schedules(7)

    connection.get.assert_awaited_once_with(
        "/api/EnergySetup/GetDualTariffEnergyPrices?hubId=7", oauth=True
    )


@pytest.mark.parametrize("day", [date(2026, 12, 23), "2026-12-23"])
async def test_price_intervals_reads_one_day_and_passes_it_on(day):
    """The half-hour prices of a day come back as the server sent them."""
    content = {"energyPrices": [{"valueWithVAT": 14.865}], "currency": "cent"}
    connection = MockConnection({"content": content})

    assert await Hub(connection).price_intervals(7, day) == content

    connection.get.assert_awaited_once_with(
        "/api/EnergySetup/GetBestPriceIntervalsGraph?hubId=7&dateOfTariff=2026-12-23",
        oauth=True,
    )


async def test_price_intervals_without_content_is_empty():
    """A day without prices answers with an empty dictionary."""
    connection = MockConnection({"content": None})

    assert await Hub(connection).price_intervals(7, "2026-12-24") == {}
