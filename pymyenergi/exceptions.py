#  SPDX-License-Identifier: Apache-2.0
"""
Python Package for controlling Porsche Connect API.

"""

import logging
import re

_LOGGER = logging.getLogger(__name__)


class MyenergiException(Exception):
    """Class of Porsche API exceptions."""

    def __init__(self, code=None, *args, **kwargs):
        """Initialize exceptions for the Porsche API."""
        self.message = ""
        super().__init__(*args, **kwargs)
        if code is not None:
            self.code = code
            if isinstance(code, str):
                self.message = self.code
                return
            if self.code == 401:
                self.message = "UNAUTHORIZED"
            elif self.code == 404:
                self.message = "NOT_FOUND"
            elif self.code == 405:
                self.message = "MOBILE_ACCESS_DISABLED"
            elif self.code == 408:
                self.message = "VEHICLE_UNAVAILABLE"
            elif self.code == 423:
                self.message = "ACCOUNT_LOCKED"
            elif self.code == 429:
                self.message = "TOO_MANY_REQUESTS"
            elif self.code == 500:
                self.message = "SERVER_ERROR"
            elif self.code == 503:
                self.message = "SERVICE_MAINTENANCE"
            elif self.code == 504:
                self.message = "UPSTREAM_TIMEOUT"
            elif self.code > 299:
                self.message = f"UNKNOWN_ERROR_{self.code}"

    def __str__(self):
        return self.message or super().__str__() or type(self).__name__


# Logs use the same stand-ins as ha-myenergi diagnostics: 90000001, 90000002, ...
_FIRST_MOCK_SERIAL = 90000001
_mock_serials = {}


def register_serials(serials):
    """Give each serial its stand-in, numbered in order of the serials."""
    for serial in sorted(str(serial) for serial in serials):
        _mock_serials.setdefault(serial, _FIRST_MOCK_SERIAL + len(_mock_serials))


def mask_serial(serial):
    """A serial number for logs: its stand-in, never a digit of the real one."""
    return str(_mock_serials.get(str(serial), "**redacted**"))


def redact_query(url):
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


def unexpected_response(url, body):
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
    """Class of exceptions for incomplete credentials."""

    pass


class WrongAppCredentials(WrongCredentials):
    """The app login (email and password) is refused, not the hub login (serial and API key).

    A subclass of WrongCredentials, so existing `except WrongCredentials` keeps working.
    """

    pass


class UnsupportedCommand(MyenergiException):
    """The device does not support this command, so it was not sent."""

    pass


class TimeoutException(MyenergiException):
    """Class of exceptions for incomplete credentials."""

    pass
