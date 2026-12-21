from unittest.mock import MagicMock

from pymyenergi.zappi import Zappi


def make_zappi(data):
    return Zappi(MagicMock(app_email=None, app_password=None), 1, data)


# A Zappi that sends no boost minute and no boost amount (issue #19)
NO_BOOST = {"sno": 1, "sbh": 17, "sbk": 5, "mgl": 100}
# Recorded from a real Zappi after a smart boost by 06:30 was set and stopped
STORED = {"sno": 1, "sbh": 6, "sbm": 30, "sbk": 1, "mgl": 100}


def test_missing_boost_fields_are_none():
    """A boost field the Zappi does not send is None, not -1 and not 0."""
    zappi = make_zappi(NO_BOOST)
    assert zappi.smart_boost_start_hour == 17
    assert zappi.smart_boost_start_minute is None
    assert zappi.smart_boost_amount == 5
    assert zappi.boost_amount is None


def test_show_does_not_invent_a_boost_time():
    """With a boost field missing, show() says not set instead of printing 17:-1."""
    text = make_zappi(NO_BOOST).show()
    assert "Smart boost setting: not set" in text
    assert "Boost: not set" in text
    assert "-1" not in text.split("Boost: not set")[1].split("Minimum")[0]


def test_show_prints_a_stored_smart_boost_as_hours_and_minutes():
    """A full smart boost setting is printed as HH:MM."""
    text = make_zappi(STORED).show()
    assert "Smart boost setting: 06:30 add 1kWh" in text
