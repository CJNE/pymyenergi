"""The export margin setting, which the Zappi and the Libbi share."""

from collections import Counter
from typing import Any

# Callers may import both from here
from .app_read import AppRead as AppRead
from .app_read import app_read_due as app_read_due
from .base_device import BaseDevice
from .connection import Connection
from .values import as_int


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
