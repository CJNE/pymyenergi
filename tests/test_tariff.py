import json
from unittest.mock import AsyncMock

import pytest

from pymyenergi.exceptions import MyenergiException
from pymyenergi.tariff import Tariff

pytestmark = pytest.mark.asyncio


class MockConnection:
    def __init__(self, app_email="user@example.com", app_password="password"):
        self.app_email = app_email
        self.app_password = app_password
        self.post = AsyncMock(return_value={})


async def test_set_tariff_accepts_all_days_once():
    """Tariff should validate when all days are represented exactly once."""
    conn = MockConnection()
    account_tariff = Tariff(conn)
    account_tariff.energy_setup_id = "setup-1"
    tariff = [
        {
            "default_price": 15.0,
            "days": [0, 1, 2],
            "bands": [{"from": 120, "to": 300, "price": 1.0}],
        },
        {
            "default_price": 15.0,
            "days": [3, 4, 5, 6],
            "bands": [{"from": 0, "to": 120, "price": 1.0}],
        },
    ]

    assert await account_tariff.set_tariff(json.dumps(tariff)) is True
    conn.post.assert_awaited_once()


async def test_set_tariff_rejects_missing_days():
    """Tariff should fail validation when not all days are present."""
    conn = MockConnection()
    account_tariff = Tariff(conn)
    account_tariff.energy_setup_id = "setup-1"
    tariff = [
        {
            "default_price": 15.0,
            "days": [0, 1, 2],
            "bands": [{"from": 120, "to": 300, "price": 1.0}],
        },
    ]

    assert await account_tariff.set_tariff(json.dumps(tariff)) is False


async def test_set_tariff_rejects_duplicate_days():
    """Tariff should fail validation when a day appears more than once."""
    conn = MockConnection()
    account_tariff = Tariff(conn)
    account_tariff.energy_setup_id = "setup-1"
    tariff = [
        {
            "default_price": 15.0,
            "days": [0, 1, 2],
            "bands": [{"from": 120, "to": 300, "price": 1.0}],
        },
        {
            "default_price": 15.0,
            "days": [2, 3, 4, 5, 6],
            "bands": [{"from": 0, "to": 120, "price": 1.0}],
        },
    ]

    assert await account_tariff.set_tariff(json.dumps(tariff)) is False


async def test_set_tariff_translates_to_remote_api_format():
    """Tariff bands should be translated to full-day remote API tariff slots."""
    conn = MockConnection()
    account_tariff = Tariff(conn)
    account_tariff.energy_setup_id = "setup-1"
    account_tariff.energy_setup_id = 12345
    tariff = [
        {
            "default_price": 15.0,
            "days": [0, 1, 2],
            "bands": [{"from": 120, "to": 300, "price": 1.0}],
        },
        {
            "default_price": 15.0,
            "days": [3, 4, 5, 6],
            "bands": [{"from": 0, "to": 120, "price": 1.0}],
        },
    ]

    ok = await account_tariff.set_tariff(json.dumps(tariff))

    assert ok is True
    assert account_tariff.energy_setup == [
        {
            "days": [0, 1, 2],
            "tariffs": [
                {"fromMinutes": 0, "toMinutes": 120, "price": 15.0},
                {"fromMinutes": 120, "toMinutes": 300, "price": 1.0},
                {"fromMinutes": 300, "toMinutes": 1440, "price": 15.0},
            ],
            "energySetupId": 12345,
        },
        {
            "days": [3, 4, 5, 6],
            "tariffs": [
                {"fromMinutes": 0, "toMinutes": 120, "price": 1.0},
                {"fromMinutes": 120, "toMinutes": 1440, "price": 15.0},
            ],
            "energySetupId": 12345,
        },
    ]
    conn.post.assert_awaited_once_with(
        "/api/EnergySetup/SaveDualTariffEnergyPrices",
        data=account_tariff.energy_setup,
        oauth=True,
    )


async def test_set_tariff_requires_app_credentials():
    """Tariff update should fail when app credentials are not configured."""
    conn = MockConnection(app_email=None, app_password=None)
    account_tariff = Tariff(conn)
    account_tariff.energy_setup_id = "setup-1"
    tariff = [
        {
            "default_price": 15.0,
            "days": [0, 1, 2],
            "bands": [{"from": 120, "to": 300, "price": 1.0}],
        },
        {
            "default_price": 15.0,
            "days": [3, 4, 5, 6],
            "bands": [{"from": 0, "to": 120, "price": 1.0}],
        },
    ]

    assert await account_tariff.set_tariff(json.dumps(tariff)) is False
    conn.post.assert_not_awaited()


async def test_set_tariff_no_default_price_with_full_coverage():
    """Tariff without default_price should be accepted when bands cover the full day."""
    conn = MockConnection()
    account_tariff = Tariff(conn)
    account_tariff.energy_setup_id = "setup-1"
    tariff = [
        {
            "days": [0, 1, 2],
            "bands": [
                {"from": 0, "to": 720, "price": 15.0},
                {"from": 720, "to": 1440, "price": 1.0},
            ],
        },
        {
            "days": [3, 4, 5, 6],
            "bands": [
                {"from": 0, "to": 1440, "price": 5.0},
            ],
        },
    ]

    assert await account_tariff.set_tariff(json.dumps(tariff)) is True
    conn.post.assert_awaited_once()


async def test_set_tariff_no_default_price_with_gap_fails():
    """Tariff without default_price should fail when bands leave a gap."""
    conn = MockConnection()
    account_tariff = Tariff(conn)
    account_tariff.energy_setup_id = "setup-1"
    tariff = [
        {
            "days": [0, 1, 2],
            "bands": [
                {"from": 0, "to": 720, "price": 15.0},
                # gap: 720-1440 is not covered
            ],
        },
        {
            "days": [3, 4, 5, 6],
            "bands": [
                {"from": 0, "to": 1440, "price": 5.0},
            ],
        },
    ]

    assert await account_tariff.set_tariff(json.dumps(tariff)) is False
    conn.post.assert_not_awaited()


async def test_get_tariff_condenses_to_default_price():
    """get_tariff should identify the most-used price as default and omit its bands."""
    conn = MockConnection()
    account_tariff = Tariff(conn)
    account_tariff.energy_setup_id = "setup-1"
    # Simulate cached energy_setup (remote API format).
    account_tariff.energy_setup = [
        {
            "days": [0, 1, 2],
            "tariffs": [
                {"fromMinutes": 0, "toMinutes": 120, "price": 15.0},
                {"fromMinutes": 120, "toMinutes": 300, "price": 1.0},
                {"fromMinutes": 300, "toMinutes": 1440, "price": 15.0},
            ],
        },
        {
            "days": [3, 4, 5, 6],
            "tariffs": [
                {"fromMinutes": 0, "toMinutes": 120, "price": 1.0},
                {"fromMinutes": 120, "toMinutes": 1440, "price": 15.0},
            ],
        },
    ]

    result = await account_tariff.get_tariff()

    assert result == [
        {
            "days": [0, 1, 2],
            "default_price": 15.0,
            "bands": [{"from": 120, "to": 300, "price": 1.0}],
        },
        {
            "days": [3, 4, 5, 6],
            "default_price": 15.0,
            "bands": [{"from": 0, "to": 120, "price": 1.0}],
        },
    ]


async def test_get_tariff_ignores_a_block_without_bands():
    """A day group with no price bands has no usable tariff; the others are kept."""
    account_tariff = Tariff(AsyncMock())
    account_tariff.energy_setup = [
        {"days": [1, 2], "tariffs": []},
        {
            "days": [0, 6],
            "tariffs": [
                {"fromMinutes": 0, "toMinutes": 420, "price": 1},
                {"fromMinutes": 420, "toMinutes": 1440, "price": 15},
            ],
        },
    ]

    assert await account_tariff.get_tariff() == [
        {
            "days": [0, 6],
            "default_price": 15,
            "bands": [{"from": 0, "to": 420, "price": 1}],
        }
    ]


async def test_get_tariff_is_none_when_no_block_has_bands():
    """If every block is empty there is no usable tariff."""
    account_tariff = Tariff(AsyncMock())
    account_tariff.energy_setup = [{"days": [0, 1], "tariffs": []}]

    assert await account_tariff.get_tariff() is None


class ReadConnection:
    """Answers the app reads that Tariff.refresh makes."""

    def __init__(self, tariffs=None, hub_id="hub1"):
        self.app_email = "user@example.com"
        self.app_password = "password"
        self.hub_id = hub_id
        self.urls = []
        self.tariffs = tariffs
        self.post = AsyncMock(return_value={})
        if tariffs is None:
            self.tariffs = [
                {
                    "energySetupId": "abc",
                    "days": [0, 1, 2, 3, 4, 5, 6],
                    "tariffs": [
                        {"id": "x", "fromMinutes": 0, "toMinutes": 1440, "price": 15}
                    ],
                }
            ]

    async def discoverHubs(self):
        self.hub_id = "hub-found"

    async def get(self, url, data=None, oauth=False):
        self.urls.append(url)
        if "EnergyProvider" in url:
            return {"content": {"energyProvider": "Octopus", "tariffName": "Go"}}
        return {"content": self.tariffs}


async def test_refresh_reads_the_provider_and_tariff_of_the_hub():
    """refresh() reads the energy provider and tariff of the known hub; band ids are dropped."""
    conn = ReadConnection()
    account_tariff = Tariff(conn)

    await account_tariff.refresh()

    assert account_tariff.energy_provider == {
        "energyProvider": "Octopus",
        "tariffName": "Go",
    }
    assert account_tariff.energy_setup_id == "abc"
    assert account_tariff.energy_setup[0]["days"] == [0, 1, 2, 3, 4, 5, 6]
    assert "id" not in account_tariff.energy_setup[0]["tariffs"][0]
    assert all("hubId=hub1" in url for url in conn.urls)


async def test_refresh_looks_up_the_hub_when_it_is_not_known():
    """Without a hub id the account finds the hub itself before reading the tariff."""
    conn = ReadConnection(hub_id="")
    account_tariff = Tariff(conn)

    await account_tariff.refresh()

    assert all("hubId=hub-found" in url for url in conn.urls)


async def test_refresh_without_app_login_reads_nothing():
    """Without app credentials nothing is requested and the data stays empty."""
    conn = ReadConnection()
    conn.app_email = None
    account_tariff = Tariff(conn)

    await account_tariff.refresh()

    assert conn.urls == []
    assert account_tariff.energy_setup is None


async def test_refresh_without_a_tariff_on_the_account():
    """An empty tariff answer means no tariff; it must not raise."""
    account_tariff = Tariff(ReadConnection(tariffs=[]))

    await account_tariff.refresh()

    assert account_tariff.energy_provider is not None
    assert account_tariff.energy_setup is None
    assert account_tariff.energy_setup_id is None
    assert await account_tariff.get_tariff() is None


async def test_refresh_clears_a_tariff_that_was_removed():
    """A tariff seen earlier is forgotten when the account no longer has one."""
    account_tariff = Tariff(ReadConnection(tariffs=[]))
    account_tariff.energy_setup = [{"days": [0], "tariffs": []}]
    account_tariff.energy_setup_id = "old"

    await account_tariff.refresh()

    assert account_tariff.energy_setup is None
    assert account_tariff.energy_setup_id is None


async def test_set_tariff_without_a_tariff_on_the_account_is_refused():
    """Saving needs the id of the existing tariff setup; without one nothing is sent."""
    conn = ReadConnection(tariffs=[])
    account_tariff = Tariff(conn)
    await account_tariff.refresh()
    tariff = [{"days": [0, 1, 2, 3, 4, 5, 6], "default_price": 15, "bands": []}]

    assert await account_tariff.set_tariff(json.dumps(tariff)) is False
    conn.post.assert_not_awaited()


async def test_refresh_does_not_change_the_reply_it_was_given():
    """The band ids are dropped from a copy; the reply of the connection stays as it was."""
    conn = ReadConnection()
    reply = conn.tariffs
    account_tariff = Tariff(conn)

    await account_tariff.refresh()

    assert reply[0]["tariffs"][0]["id"] == "x"
    assert "id" not in account_tariff.energy_setup[0]["tariffs"][0]


async def test_refresh_keeps_a_band_without_an_id():
    """A band the server sends without an id is no reason to fail."""
    band = {"fromMinutes": 0, "toMinutes": 1440, "price": 15}
    conn = ReadConnection(
        tariffs=[{"energySetupId": "abc", "days": [0, 1], "tariffs": [band]}]
    )
    account_tariff = Tariff(conn)

    await account_tariff.refresh()

    assert account_tariff.energy_setup == [{"days": [0, 1], "tariffs": [band]}]


async def test_refresh_skips_a_tariff_block_with_missing_fields():
    """A block without days or bands is skipped; the others are kept."""
    good = {
        "energySetupId": "abc",
        "days": [0, 1],
        "tariffs": [{"id": "x", "fromMinutes": 0, "toMinutes": 1440, "price": 15}],
    }
    conn = ReadConnection(tariffs=[{"energySetupId": "abc"}, "nonsense", good])
    account_tariff = Tariff(conn)

    await account_tariff.refresh()

    assert account_tariff.energy_setup == [
        {
            "days": [0, 1],
            "tariffs": [{"fromMinutes": 0, "toMinutes": 1440, "price": 15}],
        }
    ]
    assert account_tariff.energy_setup_id == "abc"


async def test_refresh_without_a_setup_id_has_no_setup_id():
    """A tariff block without energySetupId gives no id (saving is then refused), not a crash."""
    conn = ReadConnection(tariffs=[{"days": [0], "tariffs": []}])
    account_tariff = Tariff(conn)

    await account_tariff.refresh()

    assert account_tariff.energy_setup_id is None


@pytest.mark.parametrize("reply", [{}, {"error": "denied"}, [], None])
async def test_refresh_with_a_reply_without_content_is_an_error(reply):
    """An HTTP 200 whose body has no content (an error object) raises MyenergiException."""
    conn = ReadConnection()
    conn.get = AsyncMock(return_value=reply)
    account_tariff = Tariff(conn)

    with pytest.raises(MyenergiException):
        await account_tariff.refresh()
