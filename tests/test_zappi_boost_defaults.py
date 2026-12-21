from unittest.mock import MagicMock

from pymyenergi.zappi import Zappi

# What a Zappi without a scheduled boost sends (issue #19): the API leaves out
# fields that are 0, so sbm (minute) and tbk (boost amount) are missing.
NO_BOOST = {"sno": 1, "sbh": 17, "sbk": 5, "mgl": 100}


def test_missing_boost_fields_mean_zero_not_minus_one():
    """A boost field the Zappi leaves out reads as 0, not -1."""
    zappi = Zappi(MagicMock(app_email=None, app_password=None), 1, NO_BOOST)
    assert zappi.smart_boost_start_hour == 17
    assert zappi.smart_boost_start_minute == 0
    assert zappi.smart_boost_amount == 5
    assert zappi.boost_amount == 0


def test_show_prints_the_smart_boost_time_as_hours_and_minutes():
    """show() prints 17:00, not 17:-1, and no negative boost amount."""
    text = Zappi(MagicMock(app_email=None, app_password=None), 1, NO_BOOST).show()
    assert "Smart Boost start at 17:00 add 5kWh" in text
    assert "Boost with 0kWh" in text
    assert "-1" not in text.split("Boost with")[1].split("Minimum")[0]
