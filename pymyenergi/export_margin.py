import logging
from time import monotonic

from .exceptions import MyenergiException

_LOGGER = logging.getLogger(__name__)

# Seconds between reads of app settings. They only change when someone changes them.
APP_SETTINGS_INTERVAL = 300


def app_read_due(read_at):
    """Whether app settings last asked for at `read_at` should be asked for again."""
    return read_at is None or monotonic() - read_at >= APP_SETTINGS_INTERVAL


class ExportMarginMixin:
    """Export margin setting, shared by Zappi and Libbi.

    Both devices use the same app call. It needs the app login (app_email and
    app_password) on the connection. The class using this must have
    `_connection`, `_serialno` and an `_extra_data` dict.
    """

    _export_margin_read_at = None
    _export_margin_failed = False

    async def _refresh_export_margin(self):
        """Read the export margin from the app, if there is an app login.

        Every poll calls this, so it asks the app at most every 5 minutes, also
        after a failed read. A failure is warned about once, until a read works.
        """
        if not (self._connection.app_email and self._connection.app_password):
            return
        if not app_read_due(self._export_margin_read_at):
            return
        self._export_margin_read_at = monotonic()
        try:
            settings = await self._connection.trpc_get(
                "device.userDeviceSettings.getSettings",
                {"deviceSerialNo": str(self._serialno)},
            )
        except MyenergiException as e:
            level = logging.DEBUG if self._export_margin_failed else logging.WARNING
            _LOGGER.log(level, f"Could not fetch the export margin: {e}")
            self._export_margin_failed = True
            return
        self._export_margin_failed = False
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
