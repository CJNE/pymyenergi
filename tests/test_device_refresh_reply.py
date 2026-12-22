import pytest

from pymyenergi.eddi import Eddi
from pymyenergi.exceptions import MyenergiException
from pymyenergi.harvi import Harvi
from pymyenergi.libbi import Libbi
from pymyenergi.zappi import Zappi

pytestmark = pytest.mark.asyncio


class ReplyConnection:
    def __init__(self, reply):
        self.reply = reply

    async def get(self, url, data=None, oauth=False):
        return self.reply


@pytest.mark.parametrize("device_class", [Zappi, Eddi, Harvi, Libbi])
@pytest.mark.parametrize(
    "shape", ["error", "list", "empty", "not a list", "not an object"]
)
async def test_refresh_of_one_device_raises_myenergi_exception(device_class, shape):
    """An error object or another shape is a MyenergiException, not a KeyError."""
    device = device_class(None, 1, {"sno": 1})
    reply = {
        "error": {"status": "-14"},
        "list": [],
        "empty": {device.kind: []},
        "not a list": {device.kind: 5},
        "not an object": {device.kind: [5]},
    }[shape]
    device._connection = ReplyConnection(reply)

    with pytest.raises(MyenergiException, match="Unexpected response"):
        await device.fetch_data()


async def test_refresh_of_one_device_reads_a_good_reply():
    zappi = Zappi(ReplyConnection({"zappi": [{"sno": 1, "sta": 3}]}), 1)

    assert await zappi.fetch_data() == {"sno": 1, "sta": 3}
