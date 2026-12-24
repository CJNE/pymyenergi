"""A value from the API that the library cannot name is logged once as a warning"""

import logging
from unittest.mock import AsyncMock

import pytest

from pymyenergi.eddi import Eddi
from pymyenergi.libbi import Libbi
from pymyenergi.zappi import Zappi


def warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


def libbi_mode(device):
    return device.get_mode_description(device.local_mode)


# device class, API key, value without a name, how to read it, result
UNKNOWN = [
    (Zappi, "zmo", 99, lambda d: d.charge_mode, None),
    (Zappi, "sta", 99, lambda d: d.status, None),
    (Zappi, "sta", 2, lambda d: d.status, "Unkn2"),
    (Zappi, "zsh", 99, lambda d: d.app_status, None),
    (Zappi, "pst", "X9", lambda d: d.plug_status, ""),
    (Zappi, "phaseSetting", "TWO_PHASE", lambda d: d.num_phases, ""),
    (Eddi, "sta", 99, lambda d: d.status, None),
    (Eddi, "sta", 0, lambda d: d.status, "Unkn0"),
    (Libbi, "sta", 99, lambda d: d.status, None),
    (Libbi, "lmo", "CAPTURE", libbi_mode, "???"),
    # A wrong type must not crash the read
    (Zappi, "pst", ["A"], lambda d: d.plug_status, ""),
    (Libbi, "sta", {"a": 1}, lambda d: d.status, None),
]


@pytest.mark.parametrize("device_class,key,value,read,result", UNKNOWN)
def test_unknown_value_is_warned_once(caplog, device_class, key, value, read, result):
    """One warning with the key and value, however often it is read."""
    device = device_class(None, 1, {key: value})
    assert read(device) == result
    assert read(device) == result
    [message] = warnings(caplog)
    assert f"{key}={value!r}" in message
    assert device.kind in message


@pytest.mark.parametrize("sta", [9, 99])
def test_unknown_sta_is_warned_when_app_status_falls_back_to_it(caplog, sta):
    """zsh 6 reads sta: an unknown one is reported, once, under sta and not zsh."""
    zappi = Zappi(None, 1, {"zsh": 6, "sta": sta})
    assert zappi.app_status == "waiting for ev"
    [message] = warnings(caplog)
    assert f"sta={sta}" in message
    # status reads the same value: no second warning
    assert zappi.status is None
    assert len(warnings(caplog)) == 1


@pytest.mark.parametrize("data", [{"sta": 3}, {}, {"sta": 1, "lck": 1}])
def test_zsh_6_is_not_warned(caplog, data):
    """zsh 6 is a known code, whichever way it reads."""
    Zappi(None, 1, {"zsh": 6, **data}).app_status  # noqa: B018
    assert warnings(caplog) == []


def test_a_new_unknown_value_is_warned_again(caplog):
    """A second, different unknown value is news too."""
    zappi = Zappi(None, 1, {"sta": 98})
    zappi.status  # noqa: B018
    zappi.data = {"sta": 99}
    zappi.status  # noqa: B018
    assert len(warnings(caplog)) == 2


def test_an_unknown_value_that_comes_back_is_warned_again(caplog):
    """Each time the value appears is news, but not every poll while it stays."""
    zappi = Zappi(None, 1, {"zsh": 6, "sta": 99})
    for sta in (99, 99, 3, 99, 99):
        zappi.data = {"zsh": 6, "sta": sta}
        zappi.status, zappi.app_status  # noqa: B018
    assert len(warnings(caplog)) == 2


# device class, API key, value without a name, how to read it, command
COMMANDS = [
    (Zappi, "zmo", 99, lambda d: d.charge_mode, lambda d: d.set_charge_mode("Eco")),
    (
        Zappi,
        "phaseSetting",
        "TWO_PHASE",
        lambda d: d.num_phases,
        lambda d: d.set_phase_setting("1"),
    ),
    (Eddi, "sta", 99, lambda d: d.status, lambda d: d.set_operating_mode("Stopped")),
    (Libbi, "lmo", "CAPTURE", libbi_mode, lambda d: d.set_operating_mode("Normal")),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("device_class,key,value,read,command", COMMANDS)
async def test_an_unknown_value_that_comes_back_after_a_command_is_warned_again(
    caplog, device_class, key, value, read, command
):
    """A command replaces the value between two polls: its return is news."""
    connection = AsyncMock()
    connection.get.return_value = {"status": 0}
    device = device_class(connection, 1, {key: value})
    read(device)
    await command(device)
    assert device.data[key] != value
    device.data = {key: value}
    read(device)
    assert len(warnings(caplog)) == 2


EMPTY_KEYS = ["sta", "zmo", "zsh", "pst", "phaseSetting", "lmo"]


@pytest.mark.parametrize(
    "data",
    [
        {},
        dict.fromkeys(EMPTY_KEYS),
        dict.fromkeys(EMPTY_KEYS, ""),
        {"zsh": 6, "sta": ""},
    ],
)
def test_missing_values_are_not_warned(caplog, data):
    """A key the API leaves out, or sends empty, is not an unknown value."""
    zappi = Zappi(None, 1, data)
    zappi.charge_mode, zappi.status, zappi.plug_status  # noqa: B018
    zappi.app_status, zappi.num_phases  # noqa: B018
    eddi = Eddi(None, 1, data)
    eddi.status  # noqa: B018
    libbi = Libbi(None, 1, data)
    libbi.status, libbi_mode(libbi)  # noqa: B018
    assert warnings(caplog) == []


def test_known_values_are_not_warned(caplog):
    """Normal values stay quiet."""
    zappi = Zappi(
        None,
        1,
        {"zmo": 2, "sta": 3, "zsh": 12, "pst": "U", "phaseSetting": "AUTO"},
    )
    zappi.charge_mode, zappi.status, zappi.plug_status  # noqa: B018
    zappi.app_status, zappi.num_phases, zappi.smartregs_charge_delay  # noqa: B018
    Eddi(None, 1, {"sta": 6}).status  # noqa: B018
    libbi = Libbi(None, 1, {"sta": 5, "lmo": "BALANCE"})
    libbi.status, libbi_mode(libbi)  # noqa: B018
    assert warnings(caplog) == []
