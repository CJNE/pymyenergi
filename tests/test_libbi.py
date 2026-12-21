import json
from unittest.mock import AsyncMock

import pytest

from pymyenergi.libbi import Libbi

pytestmark = pytest.mark.asyncio


class MockLibbiConnection:
    def __init__(self, app_email="user@example.com", app_password="password"):
        self.app_email = app_email
        self.app_password = app_password
        self.post = AsyncMock(return_value={})


async def test_refresh(libbi_fetch_data_fixture):
    """Test Libbi data"""
    libbi = Libbi({}, 24047164)
    await libbi.refresh()
    assert libbi.serial_number == 24047164


async def test_set_tariff_accepts_all_days_once():
    """Tariff should validate when all days are represented exactly once."""
    conn = MockLibbiConnection()
    libbi = Libbi(conn, 24047164)
    libbi._extra_data["energy_setup_id"] = "setup-1"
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

    assert await libbi.set_tariff(json.dumps(tariff)) is True
    conn.post.assert_awaited_once()


async def test_set_tariff_rejects_missing_days():
    """Tariff should fail validation when not all days are present."""
    conn = MockLibbiConnection()
    libbi = Libbi(conn, 24047164)
    libbi._extra_data["energy_setup_id"] = "setup-1"
    tariff = [
        {
            "default_price": 15.0,
            "days": [0, 1, 2],
            "bands": [{"from": 120, "to": 300, "price": 1.0}],
        },
    ]

    assert await libbi.set_tariff(json.dumps(tariff)) is False


async def test_set_tariff_rejects_duplicate_days():
    """Tariff should fail validation when a day appears more than once."""
    conn = MockLibbiConnection()
    libbi = Libbi(conn, 24047164)
    libbi._extra_data["energy_setup_id"] = "setup-1"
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

    assert await libbi.set_tariff(json.dumps(tariff)) is False


async def test_set_tariff_translates_to_remote_api_format():
    """Tariff bands should be translated to full-day remote API tariff slots."""
    conn = MockLibbiConnection()
    libbi = Libbi(conn, 24047164)
    libbi._extra_data["energy_setup_id"] = "setup-1"
    libbi._extra_data["energy_setup_id"] = 12345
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

    ok = await libbi.set_tariff(json.dumps(tariff))

    assert ok is True
    assert libbi._extra_data["energy_setup"] == [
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
        data=libbi._extra_data["energy_setup"],
        oauth=True,
    )


async def test_set_tariff_requires_app_credentials():
    """Tariff update should fail when app credentials are not configured."""
    conn = MockLibbiConnection(app_email=None, app_password=None)
    libbi = Libbi(conn, 24047164)
    libbi._extra_data["energy_setup_id"] = "setup-1"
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

    assert await libbi.set_tariff(json.dumps(tariff)) is False
    conn.post.assert_not_awaited()


async def test_set_tariff_no_default_price_with_full_coverage():
    """Tariff without default_price should be accepted when bands cover the full day."""
    conn = MockLibbiConnection()
    libbi = Libbi(conn, 24047164)
    libbi._extra_data["energy_setup_id"] = "setup-1"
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

    assert await libbi.set_tariff(json.dumps(tariff)) is True
    conn.post.assert_awaited_once()


async def test_set_tariff_no_default_price_with_gap_fails():
    """Tariff without default_price should fail when bands leave a gap."""
    conn = MockLibbiConnection()
    libbi = Libbi(conn, 24047164)
    libbi._extra_data["energy_setup_id"] = "setup-1"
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

    assert await libbi.set_tariff(json.dumps(tariff)) is False
    conn.post.assert_not_awaited()


async def test_get_tariff_condenses_to_default_price():
    """get_tariff should identify the most-used price as default and omit its bands."""
    conn = MockLibbiConnection()
    libbi = Libbi(conn, 24047164)
    libbi._extra_data["energy_setup_id"] = "setup-1"
    # Simulate cached energy_setup (remote API format).
    libbi._extra_data["energy_setup"] = [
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

    result = await libbi.get_tariff()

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


class ReadConnection:
    """Answers the app reads that Libbi.refresh_extra makes."""

    def __init__(self, hub_id):
        self.app_email = "user@example.com"
        self.app_password = "password"
        self.hub_id = hub_id
        self.urls = []

    async def get(self, url, data=None, oauth=False):
        self.urls.append(url)
        if "LibbiMode" in url:
            return {"content": {"24047164": True}}
        if "LibbiChargeSetup" in url:
            return {"content": {"energyTarget": 5000}}
        if "EnergyProvider" in url:
            return {"content": {"energyProvider": "Octopus", "tariffName": "Go"}}
        return {
            "content": [
                {
                    "energySetupId": "abc",
                    "days": [0, 1, 2, 3, 4, 5, 6],
                    "tariffs": [
                        {"id": "x", "fromMinutes": 0, "toMinutes": 1440, "price": 15}
                    ],
                }
            ]
        }


async def test_refresh_extra_reads_the_tariff_when_the_hub_is_known():
    """With a hub id the Libbi also reads its energy provider and tariff."""
    conn = ReadConnection(hub_id="hub1")
    libbi = Libbi(conn, 24047164, {"sno": 24047164})

    await libbi.refresh_extra()

    assert libbi.energy_provider == {"energyProvider": "Octopus", "tariffName": "Go"}
    assert libbi.energy_setup[0]["days"] == [0, 1, 2, 3, 4, 5, 6]
    assert "id" not in libbi.energy_setup[0]["tariffs"][0]
    assert any("hubId=hub1" in url for url in conn.urls)


async def test_refresh_extra_skips_the_tariff_without_a_hub_id():
    """Callers that never looked up the hub (Home Assistant) get the same two reads as before."""
    conn = ReadConnection(hub_id="")
    libbi = Libbi(conn, 24047164, {"sno": 24047164})

    await libbi.refresh_extra()

    assert len(conn.urls) == 2
    assert libbi.charge_target == 5.0


class EmptyTariffConnection(ReadConnection):
    """Like ReadConnection, but the account has no tariff set up."""

    def __init__(self, tariffs):
        super().__init__(hub_id="hub1")
        self.tariffs = tariffs
        self.post = AsyncMock(return_value={})

    async def get(self, url, data=None, oauth=False):
        if "GetDualTariffEnergyPrices" in url:
            self.urls.append(url)
            return {"content": self.tariffs}
        return await super().get(url, data, oauth)


async def test_refresh_extra_without_a_tariff_on_the_account():
    """An empty tariff answer means no tariff; it must not raise or break the other reads."""
    libbi = Libbi(EmptyTariffConnection([]), 24047164, {"sno": 24047164})

    await libbi.refresh_extra()

    assert libbi.energy_setup is None
    assert libbi.energy_setup_id is None
    assert libbi.charge_target == 5.0
    assert await libbi.get_tariff() is None


async def test_refresh_extra_clears_a_tariff_that_was_removed():
    """A tariff seen earlier is forgotten when the account no longer has one."""
    conn = EmptyTariffConnection([])
    libbi = Libbi(conn, 24047164, {"sno": 24047164})
    libbi._extra_data["energy_setup"] = [{"days": [0], "tariffs": []}]
    libbi._extra_data["energy_setup_id"] = "old"

    await libbi.refresh_extra()

    assert libbi.energy_setup is None


async def test_get_tariff_ignores_a_block_without_bands():
    """A day group with no price bands has no usable tariff; the others are kept."""
    libbi = Libbi(AsyncMock(), 24047164, {"sno": 24047164})
    libbi._extra_data["energy_setup"] = [
        {"days": [1, 2], "tariffs": []},
        {
            "days": [0, 6],
            "tariffs": [
                {"fromMinutes": 0, "toMinutes": 420, "price": 1},
                {"fromMinutes": 420, "toMinutes": 1440, "price": 15},
            ],
        },
    ]

    assert await libbi.get_tariff() == [
        {
            "days": [0, 6],
            "default_price": 15,
            "bands": [{"from": 0, "to": 420, "price": 1}],
        }
    ]


async def test_get_tariff_is_none_when_no_block_has_bands():
    """If every block is empty there is no usable tariff."""
    libbi = Libbi(AsyncMock(), 24047164, {"sno": 24047164})
    libbi._extra_data["energy_setup"] = [{"days": [0, 1], "tariffs": []}]

    assert await libbi.get_tariff() is None


async def test_set_tariff_without_a_tariff_on_the_account_is_refused():
    """Saving needs the id of the existing tariff setup; without one nothing is sent."""
    conn = EmptyTariffConnection([])
    libbi = Libbi(conn, 24047164, {"sno": 24047164})
    await libbi.refresh_extra()
    tariff = [{"days": [0, 1, 2, 3, 4, 5, 6], "default_price": 15, "bands": []}]

    assert await libbi.set_tariff(json.dumps(tariff)) is False
    conn.post.assert_not_awaited()


async def test_show_with_a_provider_but_no_tariff_does_not_fail():
    """show() prints the provider even when the account has no tariff setup."""
    libbi = Libbi(EmptyTariffConnection([]), 24047164, {"sno": 24047164})
    await libbi.refresh_extra()

    assert "Provider: Octopus" in libbi.show()
