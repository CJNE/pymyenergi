"""Every value read from myenergi has the type the property declares.

The API is undocumented: a value of another type is converted when that loses
nothing, and is unknown (None) otherwise.
"""

from unittest.mock import AsyncMock

import pytest

from pymyenergi.client import MyenergiClient
from pymyenergi.eddi import Eddi
from pymyenergi.exceptions import MyenergiException
from pymyenergi.hub import Hub
from pymyenergi.libbi import Libbi
from pymyenergi.zappi import Zappi


@pytest.mark.parametrize(
    ("sent", "expected"),
    [("False", False), ("True", True), (False, False), (True, True), ("?", False)],
)
def test_flags_sent_as_text_are_read_as_flags(sent, expected):
    """A Libbi was recorded sending "False", which is true as a Python value."""
    zappi = Zappi(
        AsyncMock(), 1, {"newBootloaderAvailable": sent, "beingTamperedWith": sent}
    )

    assert zappi.update_available is expected
    assert zappi.being_tampered_with is expected


@pytest.mark.parametrize(
    ("key", "name", "sent", "expected"),
    [
        ("pri", "priority", "2", 2),
        ("pri", "priority", 2.0, 2),
        ("pri", "priority", 2.5, None),
        ("pri", "priority", True, None),
        ("grd", "power_grid", "lots", None),
        ("gen", "power_generated", {}, None),
        ("vol", "supply_voltage", "2400", 240.0),
        ("frq", "supply_frequency", "50.1", 50.1),
        ("frq", "supply_frequency", 50, 50.0),
        ("frq", "supply_frequency", "nan", None),
        ("che", "charge_added", "lots", None),
        ("lck", "locked", "17", True),
        ("lck", "locked", "x", None),
        ("mgl", "minimum_green_level", [], None),
        ("fwv", "firmware_version", 5, None),
        ("sno", "serial_number", "12", 12),
    ],
)
def test_a_value_is_returned_in_its_declared_type(key, name, sent, expected):
    """What means the same is converted; anything else is unknown, never passed on."""
    value = getattr(Zappi(AsyncMock(), 1, {key: sent}), name)

    assert value == expected
    assert type(value) is type(expected)


@pytest.mark.parametrize(
    ("device", "data", "name", "expected"),
    [
        (Zappi, {"sta": "3"}, "status", "Charging"),
        (Zappi, {"zmo": "1"}, "charge_mode", "Fast"),
        (Zappi, {"zsh": "12"}, "app_status", "Charging"),
        (Zappi, {"sta": 3.0}, "status", "Charging"),
        (Eddi, {"sta": "3"}, "status", "Diverting"),
        (Libbi, {"sta": "0"}, "status", "Off"),
        (Zappi, {"sta": True}, "status", None),
        (Zappi, {"sta": "x"}, "status", None),
        (Zappi, {"pst": "A"}, "plug_status", "EV Disconnected"),
    ],
)
def test_a_status_code_sent_as_text_is_still_named(device, data, name, expected):
    """A code is converted like any other number; True is not a code."""
    assert getattr(device(AsyncMock(), 1, data), name) == expected


@pytest.mark.asyncio
async def test_an_eddi_stopped_as_text_is_shown_paused_when_started():
    """The stopped code is recognised when it came as text."""
    connection = AsyncMock()
    connection.get.return_value = {"status": 0}
    eddi = Eddi(connection, 1, {"sta": "6"})

    await eddi.set_operating_mode("Normal")

    assert eddi.status == "Paused"


def test_a_clamp_with_values_of_another_type_does_not_break_the_totals():
    """A clamp power that is not a number is left out, not added up as text."""
    zappi = Zappi(
        AsyncMock(),
        1,
        {"ectt1": "Grid", "ectp1": "100", "ectt2": "Grid", "ectp2": "x", "ectt3": 7},
    )

    assert zappi.ct1.power == 100
    assert zappi.ct3.name == "None"
    assert zappi.ct_groups == {"ct_grid": 100}


def test_a_probe_value_that_is_not_a_number_is_no_probe():
    """The temperature stays an int."""
    assert Eddi(AsyncMock(), 1, {"tp1": "x", "tp2": None}).temp_1 == -1


def test_an_unusable_value_is_warned_about_once(caplog):
    """So it can be reported, without filling the log on every read."""
    zappi = Zappi(AsyncMock(), 1, {"pri": "high"})

    assert (zappi.priority, zappi.priority) == (None, None)
    assert caplog.text.count("pri='high'") == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(("sent", "expected"), [("500", 500), ("x", None)])
async def test_the_export_margin_is_a_whole_number(sent, expected):
    """It comes from the app, which is as undocumented as the hub."""
    connection = AsyncMock()
    connection.has_app_login = True
    connection.trpc_get.return_value = {"config": {"exportMargin": sent}}
    libbi = Libbi(connection, 1, {})

    await libbi._refresh_export_margin()

    assert libbi.export_margin == expected


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "args", "content"),
    [
        ("account_hubs", (), {"hubs": {"id": 1}}),
        ("account_hubs", (), []),
        ("current_provider", ("h",), []),
        ("price_schedules", ("h",), {"a": 1}),
        ("price_intervals", ("h", "2026-12-25"), [1]),
        ("hubs_and_devices", (), []),
        ("hubs_and_devices", (), {"hubs": {"id": 1}}),
        ("libbi_components", (1,), [1]),
        ("locations", (), {"a": 1}),
        ("energy_providers", (), {"a": 1}),
    ],
)
async def test_an_account_reply_of_another_shape_is_an_error(method, args, content):
    """ha-myenergi reads these, so it gets the declared list or object."""
    connection = AsyncMock()
    connection.get.return_value = {"content": content}

    with pytest.raises(MyenergiException):
        await getattr(Hub(connection), method)(*args)


@pytest.mark.asyncio
async def test_hub_version_and_names_stay_text():
    """A number where a name or version belongs does not become one."""
    connection = AsyncMock()
    connection.get.side_effect = [
        {"H1": [{"key": "siteName", "val": 5}]},
        [{"fwv": 3}],
    ]
    connection.username = "1"
    client = MyenergiClient(connection)

    await client.refresh()

    assert client.site_name == "Hub_1"
    assert client.firmware_version == ""
