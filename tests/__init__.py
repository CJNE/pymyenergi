from unittest.mock import MagicMock


class AsyncMock(MagicMock):
    async def __call__(self, *args, **kwargs):
        return super().__call__(*args, **kwargs)


class FakeAppLogin:
    """For fake connections: has an app login when app_email and app_password are set."""

    app_email = None
    app_password = None

    @property
    def has_app_login(self):
        return bool(self.app_email and self.app_password)
