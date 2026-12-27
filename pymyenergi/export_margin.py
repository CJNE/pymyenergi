import asyncio
import logging
from collections import Counter
from collections.abc import Awaitable
from collections.abc import Callable
from time import monotonic
from typing import Any

from .base_device import BaseDevice
from .connection import Connection
from .exceptions import MyenergiException
from .values import as_int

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


class ExportMarginMixin(BaseDevice):
    """Export margin setting, shared by Zappi and Libbi.

    Both devices use the same app call. It needs the app login (app_email and
    app_password) on the connection.
    """

    # Whether refresh_extra() reads it
    reads_export_margin = True

    def __init__(
        self,
        connection: Connection,
        serialno: int | str,
        data: dict[str, Any] | None = None,
    ) -> None:
        # Settings read from the app; the hub does not send them
        self._extra_data: dict[str, Any] = {}
        # How often each of them was changed from here
        self._changes: Counter[str] = Counter()
        self._export_margin_read = AppRead("export margin")
        super().__init__(connection, serialno, data)

    def _keep_change(self, setting: str, value: Any) -> None:
        """Remember a setting that the app accepted."""
        self._extra_data[setting] = value
        self._changes[setting] += 1

    def _keep_reading(self, setting: str, value: Any, changes: int) -> None:
        """Remember a setting that was read, unless it was changed meanwhile.

        `changes` is the number of changes when the read began. After a change
        the answer may still hold the value from before it.
        """
        if self._changes[setting] == changes:
            self._extra_data[setting] = value

    async def _refresh_export_margin(self) -> None:
        """Read the export margin from the app, if there is an app login.

        Every poll calls this; see AppRead for how often the app is asked.
        """
        if self.reads_export_margin and self._connection.has_app_login:
            await self._export_margin_read.run(self._read_export_margin)

    async def _read_export_margin(self) -> None:
        changes = self._changes["exportMargin"]
        settings = await self.app_settings()
        # A reply of the wrong type leaves the margin unknown
        if not isinstance(settings, dict):
            settings = {}
        config = settings.get("config")
        if not isinstance(config, dict):
            config = {}
        margin = as_int(config.get("exportMargin"))
        self._keep_reading("exportMargin", margin, changes)

    @property
    def export_margin(self) -> int | None:
        """Export margin in W, None unless app credentials are provided.

        A change made in the myenergi app shows within 5 minutes.
        """
        if not self._connection.has_app_login:
            return None
        return self._extra_data.get("exportMargin")

    def _show_export_margin(self) -> str:
        """The export margin line of show()"""
        if self.export_margin is None:
            return "Export margin: <unavailable>"
        return f"Export margin: {self.export_margin}W"

    async def set_export_margin(self, margin: int) -> bool:
        """Set export margin in W, 0-10000 in steps of 50. Requires app credentials"""
        # float() for the sign: int() turns -0.5 into 0
        if float(margin) < 0 or (margin := int(margin)) > 10000 or margin % 50 != 0:
            raise ValueError("Export margin must be 0-10000 W in steps of 50")
        if not self._connection.has_app_login:
            return False
        reply = await self._connection.trpc_post(
            "device.userDeviceSettings.setSettings",
            {"deviceSerialNo": str(self._serialno), "config": {"exportMargin": margin}},
        )
        # The app answers {"success": true, "commandId": "..."} (recorded 21 Dec 2026)
        if not isinstance(reply, dict) or reply.get("success") is not True:
            return False
        self._keep_change("exportMargin", margin)
        return True
