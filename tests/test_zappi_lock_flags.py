import pytest

from pymyenergi.zappi import Zappi

# `lck` is a bit field: bit 0 locked now, bit 1 lock when plugged in,
# bit 2 lock when unplugged, bit 3 charge when locked, bit 4 charge session allowed.
FLAGS = [
    "locked",
    "lock_when_pluggedin",
    "lock_when_unplugged",
    "charge_when_locked",
    "charge_session_allowed",
]


@pytest.mark.parametrize("bit,flag", list(enumerate(FLAGS)))
def test_each_lock_flag_reads_its_own_bit(bit, flag):
    """Setting one bit of `lck` turns on exactly the flag with that bit."""
    zappi = Zappi(None, 16042300, {"lck": 1 << bit})
    assert {name: getattr(zappi, name) for name in FLAGS} == {
        name: name == flag for name in FLAGS
    }


def test_lock_flags_are_off_without_lck():
    """A reply without `lck` shows every flag off."""
    zappi = Zappi(None, 16042300, {})
    assert not any(getattr(zappi, name) for name in FLAGS)
