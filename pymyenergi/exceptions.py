#  SPDX-License-Identifier: Apache-2.0
"""Exceptions of the library, and texts for logs without private data."""

import re
from collections.abc import Iterable
from typing import Any

_HTTP_ERRORS = {
    401: "UNAUTHORIZED",
    404: "NOT_FOUND",
    405: "MOBILE_ACCESS_DISABLED",
    408: "VEHICLE_UNAVAILABLE",
    423: "ACCOUNT_LOCKED",
    429: "TOO_MANY_REQUESTS",
    500: "SERVER_ERROR",
    503: "SERVICE_MAINTENANCE",
    504: "UPSTREAM_TIMEOUT",
}


class MyenergiException(Exception):
    """Something went wrong with a request to myenergi.

    `code` is the HTTP status or a text like "CONNECTION_ERROR", None when
    neither is known. `message` is the text for it.
    """

    code: int | str | None = None

    def __init__(self, code: int | str | None = None, *args: object) -> None:
        """Take the HTTP status or a text"""
        self.message = ""
        super().__init__(*args)
        if code is not None:
            self.code = code
            if isinstance(code, str):
                self.message = code
                return
            if code in _HTTP_ERRORS:
                self.message = _HTTP_ERRORS[code]
            elif code > 299:
                self.message = f"UNKNOWN_ERROR_{code}"

    def __str__(self) -> str:
        return self.message or super().__str__() or type(self).__name__


# Logs use the same stand-ins as ha-myenergi diagnostics: 90000001, 90000002, ...
_FIRST_MOCK_SERIAL = 90000001
_mock_serials: dict[str, int] = {}


def register_serials(serials: Iterable[int | str]) -> None:
    """Give each serial its stand-in, numbered in order of the serials."""
    for serial in sorted(str(serial) for serial in serials):
        _mock_serials.setdefault(serial, _FIRST_MOCK_SERIAL + len(_mock_serials))


def mask_serial(serial: int | str) -> str:
    """A serial number for logs: its stand-in, never a digit of the real one."""
    return str(_mock_serials.get(str(serial), "**redacted**"))


def redact_query(url: str) -> str:
    """The url without serial numbers and query values (hub, invitation ids), for logs."""
    path, mark, query = url.partition("?")
    # For example /cgi-jstatus-Z12345678, /cgi-jlock-12345678-00000010 and
    # /api/AccountAccess/<serial>/LibbiChargeSetup
    path = re.sub(
        r"(-[EHLZ]|-jlock-|/AccountAccess/)(\d{4,})",
        lambda match: match[1] + mask_serial(match[2]),
        path,
    )
    return path + mark + re.sub(r"=[^&]*", "=***", query)


def unexpected_response(url: str, body: Any) -> MyenergiException:
    """Exception for an HTTP 200 answer whose body has the wrong shape, e.g. an API error object."""
    # Never put the reply's values in the message: account replies can hold
    # private data, and messages end up in logs
    url = redact_query(url)
    if not isinstance(body, dict):
        return MyenergiException(
            f"Unexpected response from {url}: got {type(body).__name__}"
        )
    # Field names like U12345678 hold a serial number
    fields = [
        re.sub(r"\d{6,}", lambda match: mask_serial(match[0]), str(field))
        for field in sorted(body)
    ]
    message = f"Unexpected response from {url}: fields {fields}"
    # status and statustext are the API's own error code and reason
    if "status" in body:
        message = f"{message}, status {body['status']} {body.get('statustext', '')}"
    return MyenergiException(message)


class WrongCredentials(MyenergiException):
    """The hub login (serial and API key) is refused."""


class WrongAppCredentials(WrongCredentials):
    """The app login (email and password) is refused, not the hub login (serial and API key).

    A subclass of WrongCredentials, so existing `except WrongCredentials` keeps working.
    """


class UnsupportedCommand(MyenergiException):
    """The device does not support this command, so it was not sent."""

    pass


class TimeoutException(MyenergiException):
    """myenergi did not answer in time."""
