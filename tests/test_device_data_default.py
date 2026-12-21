import pytest

from pymyenergi.eddi import Eddi
from pymyenergi.harvi import Harvi
from pymyenergi.libbi import Libbi
from pymyenergi.zappi import Zappi


@pytest.mark.parametrize("device_class", [Zappi, Eddi, Harvi, Libbi])
def test_devices_made_without_data_do_not_share_it(device_class):
    """Two devices created without data each get their own dict."""
    first = device_class(None, 1)
    second = device_class(None, 2)

    first.data["sno"] = 1

    assert second.data == {}
    assert first.data is not second.data
