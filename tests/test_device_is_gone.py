from datetime import UTC
from datetime import datetime

import pytest

from pymyenergi.zappi import Zappi


@pytest.mark.parametrize(
    ("missing_since", "gone"), [(None, False), (datetime.now(UTC), True)]
)
def test_a_device_is_gone_as_soon_as_it_is_missing(missing_since, gone):
    """Its values are old from the first reply without it."""
    device = Zappi(None, 1)
    device.missing_since = missing_since

    assert device.is_gone is gone
