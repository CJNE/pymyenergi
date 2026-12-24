import logging
from time import monotonic

from .exceptions import MyenergiException

_LOGGER = logging.getLogger(__name__)

# Seconds between reads. The margin only changes when someone changes it.
EXPORT_MARGIN_MAX_AGE = 3600


class ExportMarginMixin:
    """Export margin setting, shared by Zappi and Libbi.

    Both devices use the same app call. It needs the app login (app_email and
    app_password) on the connection. The class using this must have
    `_connection`, `_serialno` and an `_extra_data` dict.
    """

    _export_margin_read_at = None

    async def _refresh_export_margin(self):
        """Read the export margin from the app, if there is an app login.

        Every poll calls this, so it asks the app at most once an hour, also
        after a failed read.
        """
        if not (self._connection.app_email and self._connection.app_password):
            return
        now = monotonic()
        last = self._export_margin_read_at
        if last is not None and now - last < EXPORT_MARGIN_MAX_AGE:
            return
        self._export_margin_read_at = now
        try:
            settings = await self._connection.trpc_get(
                "device.userDeviceSettings.getSettings",
                {"deviceSerialNo": str(self._serialno)},
            )
        except MyenergiException as e:
            _LOGGER.warning(f"Could not fetch the export margin: {e}")
            return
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

        A change made in the myenergi app shows within an hour.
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
