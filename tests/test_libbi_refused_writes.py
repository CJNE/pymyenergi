import pytest

from pymyenergi.exceptions import MyenergiException
from pymyenergi.libbi import Libbi

from . import FakeAppLogin

pytestmark = pytest.mark.asyncio


class AppConnection(FakeAppLogin):
    app_email = "user@example.com"
    app_password = "secret"

    def __init__(self, reply):
        self.reply = reply

    async def put(self, url, data=None, oauth=False):
        return self.reply


WRITES = [("set_charge_from_grid", True), ("set_charge_target", 5000)]


@pytest.mark.parametrize(("method", "value"), WRITES)
async def test_a_refused_write_raises_and_keeps_the_value(method, value):
    """The app says no in a 200 reply; that is not a success."""
    libbi = Libbi(AppConnection({"status": False, "message": "no"}), 10000001)

    with pytest.raises(MyenergiException, match="APP_COMMAND_REFUSED"):
        await getattr(libbi, method)(value)

    assert libbi.charge_from_grid is None
    assert libbi.charge_target is None


@pytest.mark.parametrize(("method", "value"), WRITES)
@pytest.mark.parametrize("reply", [{"status": True}, {}])
async def test_any_other_reply_is_a_success(method, value, reply):
    """These replies were never recorded, so only a clear refusal counts."""
    libbi = Libbi(AppConnection(reply), 10000001)

    assert await getattr(libbi, method)(value) is True
