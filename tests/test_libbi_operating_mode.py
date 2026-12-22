from unittest.mock import AsyncMock

import pytest

from pymyenergi.libbi import Libbi

pytestmark = pytest.mark.asyncio


async def test_set_operating_mode_prints_nothing(capsys):
    """A library must not write to stdout. It also works before the first refresh."""
    libbi = Libbi(AsyncMock(), 1, {"sno": 1})

    assert await libbi.set_operating_mode("normal")

    assert capsys.readouterr().out == ""
