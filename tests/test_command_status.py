"""Test what the devices say about the last command they were sent."""

import pytest

from pymyenergi.eddi import Eddi
from pymyenergi.libbi import Libbi
from pymyenergi.zappi import Zappi


@pytest.mark.parametrize("device_class", [Zappi, Eddi, Libbi])
@pytest.mark.parametrize(
    ("cmt", "status"),
    [
        (0, "Sending"),
        (1, "Sending"),
        (50, "Sending"),
        (252, "Sending"),
        (253, "Failed"),
        (254, "Done"),
        (255, None),
    ],
)
def test_command_status(device_class, cmt, status):
    """The code has a name: it counts up while myenergi sends the command."""
    assert device_class(None, 1, {"cmt": cmt}).command_status == status


@pytest.mark.parametrize("data", [{}, {"cmt": None}])
def test_command_status_not_sent(data, caplog):
    """A reply without the code is unknown, not a failed command."""
    assert Zappi(None, 1, data).command_status is None
    assert caplog.text == ""


@pytest.mark.parametrize("cmt", [-1, 256, "busy"])
def test_unknown_command_status(cmt, caplog):
    """A code without a meaning is unknown, and logged so users can report it."""
    assert Zappi(None, 1, {"cmt": cmt}).command_status is None
    assert "Unknown value from the myenergi zappi: cmt=" in caplog.text
