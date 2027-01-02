"""When to read from the app server, and what to log when that fails."""

import asyncio
import logging
from collections.abc import Awaitable
from collections.abc import Callable
from time import monotonic

from .exceptions import MyenergiException

_LOGGER = logging.getLogger(__name__)

# Seconds between reads of app settings. They only change when someone changes them.
APP_SETTINGS_INTERVAL = 300
# Seconds a read may take, retries included. The hub data may wait for it.
APP_READ_TIMEOUT = 30


def app_read_due(read_at: float | None) -> bool:
    """Whether app settings last asked for at `read_at` should be asked for again."""
    return read_at is None or monotonic() - read_at >= APP_SETTINGS_INTERVAL


class AppRead:
    """Timing and warnings of one kind of read from the app, of a device or account.

    The read is due every 5 minutes, also after a failed one. A failure is
    warned about once, until a read works again.
    """

    def __init__(self, what: str) -> None:
        self._what = what
        self._read_at: float | None = None
        self._has_failed = False

    async def run(self, read: Callable[[], Awaitable[None]]) -> bool:
        """Await `read()` if it is due. Returns False if it failed just now.

        A read that takes longer than APP_READ_TIMEOUT counts as failed.
        """
        if not app_read_due(self._read_at):
            return True
        self._read_at = monotonic()
        try:
            async with asyncio.timeout(APP_READ_TIMEOUT):
                await read()
        except (MyenergiException, TimeoutError) as err:
            level = logging.DEBUG if self._has_failed else logging.WARNING
            # asyncio's TimeoutError has no text
            reason = str(err) or "no answer in time"
            _LOGGER.log(level, "Could not fetch the %s: %s", self._what, reason)
            self._has_failed = True
            return False
        self._has_failed = False
        return True
