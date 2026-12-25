import logging

import pytest

from pymyenergi.eddi import Eddi
from pymyenergi.libbi import Libbi
from pymyenergi.zappi import Zappi

MISSING = [
    (Zappi, "charge_mode"),
    (Zappi, "status"),
    (Zappi, "priority"),
    (Zappi, "l1_phase"),
    (Zappi, "locked"),
    (Zappi, "lock_when_pluggedin"),
    (Zappi, "lock_when_unplugged"),
    (Zappi, "charge_when_locked"),
    (Zappi, "charge_session_allowed"),
    (Zappi, "minimum_green_level"),
    (Zappi, "pwm"),
    (Eddi, "status"),
    (Eddi, "heater_priority"),
    (Eddi, "l1_phase"),
    (Libbi, "status"),
    (Libbi, "local_mode"),
]


@pytest.mark.parametrize(("device", "name"), MISSING)
def test_a_value_the_device_did_not_send_is_none(device, name, caplog):
    """A made-up mode, status or setting looks like a real one."""
    caplog.set_level(logging.WARNING)

    assert getattr(device(None, 10000001), name) is None
    assert caplog.text == ""


@pytest.mark.parametrize("device", [Zappi, Eddi, Libbi])
def test_show_works_without_any_values(device):
    """The command line must still print a device that sends little."""
    conn = type("Conn", (), {"app_email": None, "app_password": None})()

    assert "S/N" in device(conn, 10000001).show()
