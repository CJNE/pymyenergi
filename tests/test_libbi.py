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


class ReadConnection:
    """Answers the app reads that Libbi.refresh_extra makes."""

    def __init__(self, hub_id):
        self.app_email = "user@example.com"
        self.app_password = "password"
        self.hub_id = hub_id
        self.urls = []

    async def trpc_get(self, procedure, payload):
        return {"config": {}}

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


async def test_libbi_tariff_methods_use_the_account_data():
    """Libbi.get_tariff and set_tariff work on the tariff its refresh read from the account."""
    conn = EmptyTariffConnection(
        [
            {
                "energySetupId": "abc",
                "days": [0, 1, 2, 3, 4, 5, 6],
                "tariffs": [
                    {"id": "x", "fromMinutes": 0, "toMinutes": 1440, "price": 15}
                ],
            }
        ]
    )
    libbi = Libbi(conn, 24047164, {"sno": 24047164})
    await libbi.refresh_extra()
    new = [{"days": [0, 1, 2, 3, 4, 5, 6], "default_price": 20, "bands": []}]

    assert await libbi.get_tariff() == [
        {"days": [0, 1, 2, 3, 4, 5, 6], "default_price": 15, "bands": []}
    ]
    assert await libbi.set_tariff(json.dumps(new)) is True
    assert libbi.energy_setup[0]["tariffs"][0]["price"] == 20.0
    conn.post.assert_awaited_once()


async def test_libbi_tariff_methods_without_a_tariff_on_the_account():
    """With no tariff on the account get_tariff is None and set_tariff sends nothing."""
    conn = EmptyTariffConnection([])
    libbi = Libbi(conn, 24047164, {"sno": 24047164})
    await libbi.refresh_extra()
    tariff = [{"days": [0, 1, 2, 3, 4, 5, 6], "default_price": 15, "bands": []}]

    assert await libbi.get_tariff() is None
    assert await libbi.set_tariff(json.dumps(tariff)) is False
    conn.post.assert_not_awaited()


async def test_show_with_a_provider_but_no_tariff_does_not_fail():
    """show() prints the provider even when the account has no tariff setup."""
    libbi = Libbi(EmptyTariffConnection([]), 24047164, {"sno": 24047164})
    await libbi.refresh_extra()

    assert "Provider: Octopus" in libbi.show()
