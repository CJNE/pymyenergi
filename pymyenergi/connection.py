#  SPDX-License-Identifier: Apache-2.0
"""Requests to the myenergi servers, with the hub login or the app login."""

import asyncio
import json as jsonlib
import logging
import random
import re
import threading
from typing import Any

import httpx
from botocore.exceptions import BotoCoreError
from botocore.exceptions import ClientError
from pycognito import Cognito
from pycognito.exceptions import ForceChangePasswordException
from pycognito.exceptions import MFAChallengeException
from pycognito.exceptions import WarrantException

from .exceptions import MyenergiException
from .exceptions import TimeoutException
from .exceptions import WrongAppCredentials
from .exceptions import WrongCredentials
from .exceptions import redact_query
from .exceptions import unexpected_response

_LOGGER = logging.getLogger(__name__)
# What pycognito raises when a Cognito call fails. It reads the signing keys with
# requests, whose errors are OSErrors, and takes the first of an empty list when
# a token is signed with a key it does not know.
_COGNITO_ERRORS = (ClientError, BotoCoreError, WarrantException, OSError, IndexError)
# Error codes that need the user: the same request would be refused again
_REFUSED_CODES = (
    "NotAuthorizedException",
    "PasswordResetRequiredException",
    "UserNotConfirmedException",
    "UserNotFoundException",
)
_USER_POOL_ID = "eu-west-2_E57cCJB20"
_CLIENT_ID = "2fup0dhufn5vurmprjkj599041"
# Host names like s18.myenergi.net: labels of letters, digits and hyphens
_MYENERGI_HOST = re.compile(
    r"([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+myenergi\.net", re.IGNORECASE
)
_TRPC_BASE_URL = "https://app-api.s18.myenergi.net"
LOCATION_URL = "/api/Location"

# App (OAuth) requests: temporary failures are retried a few times, waiting
# 1 s, then 2 s (each with up to 50% jitter), or as long as the server asks.
_ATTEMPTS = 3
_BASE_WAIT = 1
_MAX_RETRY_AFTER = 30


async def _pause(seconds: float) -> None:
    """Wait before a retry. Tests replace this to not really wait."""
    await asyncio.sleep(seconds)


def _wait_before_retry(attempt: int, response: httpx.Response | None = None) -> float:
    """Seconds to wait after a failed attempt (1 is the first)."""
    retry_after = response.headers.get("Retry-After", "") if response else ""
    if retry_after.isdigit():
        return min(int(retry_after), _MAX_RETRY_AFTER)
    return _BASE_WAIT * 2 ** (attempt - 1) * random.uniform(0.5, 1.5)


def _app_login_error(err: Exception) -> MyenergiException:
    """The library error for a failed AWS Cognito call (login or token renewal)."""
    if isinstance(err, ClientError):
        # For example a wrong password or an unknown email
        if err.response.get("Error", {}).get("Code") in _REFUSED_CODES:
            return WrongAppCredentials("APP_LOGIN_REFUSED")
    # pycognito's own exceptions can hold session data, so only their name is used
    if isinstance(err, (ForceChangePasswordException, MFAChallengeException)):
        return WrongAppCredentials(f"APP_LOGIN_REFUSED: {type(err).__name__}")
    if isinstance(err, WarrantException):
        return MyenergiException(f"APP_LOGIN_ERROR: {type(err).__name__}")
    return MyenergiException(f"APP_LOGIN_ERROR: {err}")


class Connection:
    """The logins for one hub, and the requests that use them.

    Creating it with an app login blocks, unless lazy_app_login is set. Pass
    your own httpx client as asyncClient to share it.
    """

    def __init__(
        self,
        username: str | None = None,
        password: str | None = None,
        app_password: str | None = None,
        app_email: str | None = None,
        timeout: int = 20,
        asyncClient: httpx.AsyncClient | None = None,
        lazy_app_login: bool = False,
    ) -> None:
        """Keep the logins, and sign in to the app unless lazy_app_login is set."""
        self.timeout = timeout
        self.director_url = "https://director.myenergi.net"
        self.base_url: str | None = None
        # A client given by the caller is used as is; otherwise make one for this connection
        self._owns_client = asyncClient is None
        self.asyncClient = httpx.AsyncClient() if asyncClient is None else asyncClient
        self.oauth_base_url = "https://myaccount.myenergi.com"
        self.trpc_base_url = _TRPC_BASE_URL
        self.username = username
        self.password = password
        self.app_password = app_password
        self.app_email = app_email
        self.auth = httpx.DigestAuth(self.username or "", self.password or "")
        self.headers = {"User-Agent": "Wget/1.14 (linux-gnu)"}
        self.oauth: Cognito | None = None
        self._app_login_refused = False
        # App requests check the token in worker threads; one at a time
        self._token_lock = threading.Lock()
        # With lazy_app_login the first app request signs in instead, so a failing
        # app login cannot stop the caller from using the hub
        if self.has_app_login and not lazy_app_login:
            self._app_login()
        self.do_query_asn = True
        self.invitation_id = ""
        self._location_known = False
        self.hub_id = ""
        _LOGGER.debug("New connection created")

    @property
    def has_app_login(self) -> bool:
        """Whether there is an app login; without it the app API cannot be used"""
        return bool(self.app_email and self.app_password)

    async def close(self) -> None:
        """Close the HTTP client, unless the caller gave it."""
        if self._owns_client:
            await self.asyncClient.aclose()

    def _app_login(self) -> None:
        """Sign in with the app email and password. Blocks."""
        if self._app_login_refused:
            # Sending a refused password over and over could lock the account
            raise WrongAppCredentials("APP_LOGIN_REFUSED")
        try:
            oauth = Cognito(_USER_POOL_ID, _CLIENT_ID, username=self.app_email)
            oauth.authenticate(password=self.app_password)
        except _COGNITO_ERRORS as err:
            error = _app_login_error(err)
            self._app_login_refused = isinstance(error, WrongAppCredentials)
            raise error from err
        # Only a login that worked is kept, so a failed one is tried again
        self.oauth = oauth
        self.oauth_headers = {"Authorization": f"Bearer {oauth.access_token}"}

    def _checkMyenergiServerURL(self, response: httpx.Response) -> None:
        """Remember the server a reply names.

        Every reply of a myenergi server names the server that holds the
        account, even one that refuses the login. A reply without that name
        (or with a blank value, or "undefined", which is what an unanswered
        login challenge carries) did not come from a myenergi server: an error page of a
        proxy, for instance. It says nothing about the credentials, so it is
        a server error, not WrongCredentials.
        """
        server = (response.headers.get("X_MYENERGI-asn") or "").strip()
        if not server or server == "undefined":
            _LOGGER.debug("Reply without a myenergi server name")
            # Might be a server problem, so ask the director again
            self.do_query_asn = True
            if response.status_code > 299:
                raise MyenergiException(response.status_code)
            raise MyenergiException("MISSING_SERVER_NAME")
        if not _MYENERGI_HOST.fullmatch(server):
            # The name receives the Digest login, so only myenergi hosts qualify
            _LOGGER.error("Reply names a host outside myenergi.net, ignoring it")
            self.do_query_asn = True
            raise MyenergiException("INVALID_SERVER_NAME")
        new_url = "https://" + server.lower()
        if new_url != self.base_url:
            _LOGGER.info("Updated myenergi active server to %s", new_url)
        self.base_url = new_url

    async def discoverLocations(self) -> None:
        """Remember the invitation id, which a guest account sends with each request."""
        if self.has_app_login:
            self._use_first_location(await self.get(LOCATION_URL, oauth=True))

    def _use_first_location(self, locs: Any) -> None:
        """Take the invitation id from the list of locations, if it is a guest's.

        An account without any location is no guest, so it needs no invitation id.
        """
        if isinstance(locs, dict) and locs.get("status") is False:
            raise unexpected_response(LOCATION_URL, locs)
        if isinstance(locs, dict) and locs.get("content") == []:
            self._location_known = True
            return
        try:
            location = locs["content"][0]
            if location["isGuestLocation"]:
                self.invitation_id = location["invitationData"]["invitationId"]
        except (KeyError, IndexError, TypeError) as err:
            raise unexpected_response(LOCATION_URL, locs) from err
        self._location_known = True

    async def find_location(self) -> None:
        """Discover the location, unless that worked before or the caller chose one."""
        if self._location_known or self.invitation_id or not self.has_app_login:
            return
        self._use_first_location(await self.get(LOCATION_URL, oauth=True))

    async def discoverHubs(self) -> None:
        """Remember the id of the first hub of the account (needed for tariffs)."""
        if self.has_app_login:
            url = "/api/Product/UserHubsAndDevices"
            hubs = await self.get(url, oauth=True)
            try:
                self.hub_id = hubs["content"]["hubs"][0]["hub"]["id"]
            except (KeyError, IndexError, TypeError) as err:
                raise unexpected_response(url, hubs) from err

    def checkAndUpdateToken(self, force: bool = False) -> None:
        """Renew the app access token if it expired (or always, with force).

        Signs in first if that has not happened yet (lazy_app_login), and again
        if the renewal is refused (the login expired or the password changed) or
        myenergi has new signing keys, which only a new login reads.
        A refused password is not sent again by this connection.
        """
        with self._token_lock:
            if self.has_app_login:
                if self.oauth is None:
                    self._app_login()
                    return
                try:
                    if force:
                        self.oauth.renew_access_token()
                    else:
                        self.oauth.check_token()
                except _COGNITO_ERRORS as err:
                    error = _app_login_error(err)
                    new_keys = isinstance(err, IndexError)
                    if not new_keys and not isinstance(error, WrongAppCredentials):
                        raise error from err
                    self._app_login()
                    return
                self.oauth_headers = {
                    "Authorization": f"Bearer {self.oauth.access_token}"
                }

    async def _send_app(
        self,
        method: str,
        url: str,
        json: Any = None,
        base: str | None = None,
        params: dict[str, str] | None = None,
    ) -> Any:
        """Send a request to the myenergi app API with the app token.

        By default that is myaccount.myenergi.com; `base` selects another host
        (the tRPC backend), `params` adds query parameters.

        - A 401 renews the token and repeats the request once; a second 401
          means the login is wrong.
        - A timeout, 429 or 5xx is retried only for reads (GET): the API is
          undocumented, so a command may have run even when it answered 429.
        """
        full_url = (base or self.oauth_base_url) + url
        # The account API needs the invitation id of a guest account
        if base is None and self.invitation_id != "":
            separator = "&" if "?" in full_url else "?"
            full_url = f"{full_url}{separator}invitationId={self.invitation_id}"
        renewed = False
        attempt = 0
        while True:
            attempt += 1
            last = attempt >= _ATTEMPTS
            # The access token expires; renewing it is a blocking AWS call
            await asyncio.to_thread(self.checkAndUpdateToken)
            try:
                _LOGGER.debug("%s %s", method, redact_query(full_url))
                response = await self.asyncClient.request(
                    method,
                    full_url,
                    json=json,
                    params=params,
                    headers=self.oauth_headers,
                    timeout=self.timeout,
                )
            except httpx.TimeoutException:
                if method != "GET" or last:
                    raise TimeoutException() from None
                await _pause(_wait_before_retry(attempt))
                continue
            except httpx.RequestError as err:
                # Connection refused, reset, DNS failure, damaged reply and so on
                raise MyenergiException("CONNECTION_ERROR") from err
            _LOGGER.debug("%s status %s", method, response.status_code)
            status = response.status_code
            if status == 200:
                try:
                    return response.json()
                except ValueError as err:
                    raise MyenergiException("APP_REPLY_NOT_JSON") from err
            if status == 401:
                if renewed:
                    raise WrongAppCredentials()
                renewed = True
                await asyncio.to_thread(self.checkAndUpdateToken, True)
                attempt -= 1  # renewing the token is not a failed attempt
                continue
            retry = method == "GET" and (status == 429 or status >= 500)
            if not retry or last:
                raise MyenergiException(status)
            await _pause(_wait_before_retry(attempt, response))

    async def _find_server(self) -> None:
        """Ask the director which myenergi server holds this hub.

        When it gives no server, the one of before is used again.
        """
        _LOGGER.debug("Get Myenergi base url from director")
        try:
            response = await self.asyncClient.get(
                self.director_url + "/cgi-jstatus-E",
                auth=self.auth,
                headers=self.headers,
                timeout=self.timeout,
            )
        except Exception as err:
            # The request that follows raises when myenergi is really down
            _LOGGER.debug("Could not reach the director: %s", type(err).__name__)
            if self.base_url is None:
                # No server known yet, so there is nothing to send the request to
                raise MyenergiException("DIRECTOR_UNREACHABLE") from err
            return
        try:
            # A 401 is left to the server, which answers it as WrongCredentials
            if response.status_code > 299 and response.status_code != 401:
                raise MyenergiException(response.status_code)
            self._checkMyenergiServerURL(response)
        except MyenergiException as err:
            if self.base_url is None:
                raise
            _LOGGER.debug("The director gave no server: %s", err)
            return
        self.do_query_asn = False

    async def _send_hub(self, method: str, url: str, json: Any = None) -> Any:
        """Send a request to the hub's myenergi server, with the hub login."""
        if self.base_url is None or self.do_query_asn:
            await self._find_server()
        full_url = f"{self.base_url}{url}"
        try:
            _LOGGER.debug("%s %s", method, redact_query(full_url))
            response = await self.asyncClient.request(
                method,
                full_url,
                auth=self.auth,
                headers=self.headers,
                timeout=self.timeout,
                json=json,
            )
        except httpx.TimeoutException as err:
            # Might be a server problem, so ask the director again next time
            self.do_query_asn = True
            raise TimeoutException() from err
        except httpx.RequestError as err:
            # Connection refused, reset, DNS failure, damaged reply and so on
            self.do_query_asn = True
            raise MyenergiException("CONNECTION_ERROR") from err
        _LOGGER.debug("%s status %s", method, response.status_code)
        self._checkMyenergiServerURL(response)
        if response.status_code == 200:
            try:
                return response.json()
            except ValueError as err:
                raise MyenergiException("HUB_REPLY_NOT_JSON") from err
        if response.status_code == 401:
            raise WrongCredentials()
        self.do_query_asn = True
        raise MyenergiException(response.status_code)

    async def send(
        self, method: str, url: str, json: Any = None, oauth: bool = False
    ) -> Any:
        """Send a request to the hub, or to the account API with oauth=True.

        Returns None for an account request without an app login.
        """
        if not oauth:
            return await self._send_hub(method, url, json)
        if self.has_app_login:
            return await self._send_app(method, url, json)
        _LOGGER.error("Trying to use OAuth without app credentials")
        return None

    async def _trpc(self, method: str, procedure: str, payload: Any) -> Any:
        """Call a procedure on the myenergi app tRPC backend (requires OAuth)"""
        if not self.has_app_login:
            _LOGGER.error("Trying to use the app API without app credentials")
            return None
        params = body = None
        if method == "GET":
            # compact separators: the server does not decode "+" as a space
            params = {"input": jsonlib.dumps(payload, separators=(",", ":"))}
        else:
            body = payload
        reply = await self._send_app(
            method,
            f"/{procedure}",
            json=body,
            base=self.trpc_base_url,
            params=params,
        )
        try:
            return reply["result"]["data"]
        except (KeyError, TypeError) as err:
            # For example an error object in a 200 reply
            raise MyenergiException("APP_REPLY_UNEXPECTED") from err

    async def trpc_get(self, procedure: str, payload: Any) -> Any:
        """Read from the app API. Returns None without an app login."""
        return await self._trpc("GET", procedure, payload)

    async def trpc_post(self, procedure: str, payload: Any) -> Any:
        """Send a change to the app API. Returns None without an app login."""
        return await self._trpc("POST", procedure, payload)

    async def get(self, url: str, data: Any = None, oauth: bool = False) -> Any:
        """Send a GET request, see send"""
        return await self.send("GET", url, data, oauth)

    async def post(self, url: str, data: Any = None, oauth: bool = False) -> Any:
        """Send a POST request, see send"""
        return await self.send("POST", url, data, oauth)

    async def put(self, url: str, data: Any = None, oauth: bool = False) -> Any:
        """Send a PUT request, see send"""
        return await self.send("PUT", url, data, oauth)

    async def delete(self, url: str, data: Any = None, oauth: bool = False) -> Any:
        """Send a DELETE request, see send"""
        return await self.send("DELETE", url, data, oauth)
