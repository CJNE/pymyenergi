import asyncio
import logging
from time import monotonic

from .exceptions import MyenergiException

_LOGGER = logging.getLogger(__name__)

# Seconds between reads of app settings. They only change when someone changes them.
APP_SETTINGS_INTERVAL = 300
# Seconds a background read may take, retries included. The hub data waits for it.
APP_READ_TIMEOUT = 30


def app_read_due(read_at):
    """Whether app settings last asked for at `read_at` should be asked for again."""
    return read_at is None or monotonic() - read_at >= APP_SETTINGS_INTERVAL


class AppRead:
    """Timing and warnings of one kind of app settings read of one device.

    The read is due every 5 minutes, also after a failed one. A failure is
    warned about once, until a read works again.
    """

    def __init__(self, what, logger):
        self._what = what
        self._logger = logger
        self._read_at = None
        self._has_failed = False

    async def run(self, read):
        """Await `read()` if it is due. Returns False if it failed just now.

        A read that takes longer than APP_READ_TIMEOUT counts as failed.
        """
        if not app_read_due(self._read_at):
            return True
        self._read_at = monotonic()
        try:
            async with asyncio.timeout(APP_READ_TIMEOUT):
                await read()
        except (MyenergiException, TimeoutError) as e:
            level = logging.DEBUG if self._has_failed else logging.WARNING
            # asyncio's TimeoutError has no text
            reason = str(e) or "no answer in time"
            self._logger.log(level, f"Could not fetch the {self._what}: {reason}")
            self._has_failed = True
            return False
        self._has_failed = False
        return True


class ExportMarginMixin:
    """Export margin setting, shared by Zappi and Libbi.

    Both devices use the same app call. It needs the app login (app_email and
    app_password) on the connection. The class using this must have
    `_connection`, `_serialno` and an `_extra_data` dict.
    """

    _export_margin_read = None

    async def _refresh_export_margin(self):
        """Read the export margin from the app, if there is an app login.

        Every poll calls this; see AppRead for how often the app is asked.
        """
        if not (self._connection.app_email and self._connection.app_password):
            return
        if self._export_margin_read is None:
            self._export_margin_read = AppRead("export margin", _LOGGER)
        await self._export_margin_read.run(self._read_export_margin)

    async def _read_export_margin(self):
        settings = await self._connection.trpc_get(
            "device.userDeviceSettings.getSettings",
            {"deviceSerialNo": str(self._serialno)},
        )
        # A reply of the wrong type leaves the margin unknown
        if not isinstance(settings, dict):
            settings = {}
        config = settings.get("config")
        if not isinstance(config, dict):
            config = {}
        self._extra_data["exportMargin"] = config.get("exportMargin")

    @property
    def export_margin(self):
        """Export margin in W, None unless app credentials are provided.

        A change made in the myenergi app shows within 5 minutes.
        """
        if self._connection.app_email and self._connection.app_password:
            return self._extra_data.get("exportMargin")
        return None

    def _show_export_margin(self):
        """The export margin line of show()"""
        if self.export_margin is None:
            return "Export margin: <unavailable>"
        return f"Export margin: {self.export_margin}W"

    async def set_export_margin(self, margin):
        """Set export margin in W, 0-10000 in steps of 50. Requires app credentials"""
        margin = int(margin)
        if margin < 0 or margin > 10000 or margin % 50 != 0:
            raise ValueError("Export margin must be 0-10000 W in steps of 50")
        if not (self._connection.app_email and self._connection.app_password):
            return False
        reply = await self._connection.trpc_post(
            "device.userDeviceSettings.setSettings",
            {"deviceSerialNo": str(self._serialno), "config": {"exportMargin": margin}},
        )
        # The app answers {"success": true, "commandId": "..."} (recorded 21 Dec 2026)
        if not isinstance(reply, dict) or reply.get("success") is not True:
            return False
        self._extra_data["exportMargin"] = margin
        return True
