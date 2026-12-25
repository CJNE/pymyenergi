from datetime import UTC
from datetime import datetime
from datetime import timedelta

import pytest

from pymyenergi.zappi import Zappi


@pytest.mark.parametrize(
    ("minutes_ago", "gone"), [(None, False), (4, False), (6, True)]
)
def test_a_device_is_gone_after_five_minutes(minutes_ago, gone):
    """Callers ask the device, so they all use the same rule."""
    device = Zappi(None, 1)
    if minutes_ago is not None:
        device.missing_since = datetime.now(UTC) - timedelta(minutes=minutes_ago)

    assert device.is_gone is gone
