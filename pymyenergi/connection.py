#  SPDX-License-Identifier: Apache-2.0
"""
Python Package for connecting to myenergi API.

"""

import asyncio
import logging
import re
import sys

import httpx
from pycognito import Cognito

from .exceptions import MyenergiException
from .exceptions import TimeoutException
from .exceptions import WrongCredentials

_LOGGER = logging.getLogger(__name__)
_USER_POOL_ID = "eu-west-2_E57cCJB20"
_CLIENT_ID = "2fup0dhufn5vurmprjkj599041"
# Host names like s18.myenergi.net: labels of letters, digits and hyphens
_MYENERGI_HOST = re.compile(
    r"([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+myenergi\.net", re.IGNORECASE
)


class Connection:
    """Connection to myenergi API."""

    def __init__(
        self,
        username: str = None,
        password: str = None,
        app_password: str = None,
        app_email: str = None,
        timeout: int = 20,
        asyncClient=httpx.AsyncClient(),
    ) -> None:
        """Initialize connection object."""
        self.timeout = timeout
        self.director_url = "https://director.myenergi.net"
        self.base_url = None
        self.asyncClient = asyncClient
        self.oauth_base_url = "https://myaccount.myenergi.com"
        self.username = username
        self.password = password
        self.app_password = app_password
        self.app_email = app_email
        self.auth = httpx.DigestAuth(self.username, self.password)
        self.headers = {"User-Agent": "Wget/1.14 (linux-gnu)"}
        if self.app_email and self.app_password:
            self.oauth = Cognito(_USER_POOL_ID, _CLIENT_ID, username=self.app_email)
            self.oauth.authenticate(password=self.app_password)
            self.oauth_headers = {"Authorization": f"Bearer {self.oauth.access_token}"}
        self.do_query_asn = True
        self.invitation_id = ""
        _LOGGER.debug("New connection created")

    def _checkMyenergiServerURL(self, response):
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
            _LOGGER.info(f"Updated myenergi active server to {new_url}")
        self.base_url = new_url

    async def discoverLocations(self):
        if self.app_email and self.app_password:
            locs = await self.get("/api/Location", oauth=True)
            # check if guest location - use the first location by default
            if locs["content"][0]["isGuestLocation"]:
                self.invitation_id = locs["content"][0]["invitationData"][
                    "invitationId"
                ]

    def checkAndUpdateToken(self):
        # check if we have oauth credentials
        if self.app_email and self.app_password:
            # check if we have to renew out token
            self.oauth.check_token()
            self.oauth_headers = {"Authorization": f"Bearer {self.oauth.access_token}"}

    async def send(self, method, url, json=None, oauth=False):
        # Use OAuth for myaccount.myenergi.com
        if oauth:
            # check if we have oauth credentials
            if self.app_email and self.app_password:
                # The access token expires; renewing it is a blocking AWS call
                await asyncio.to_thread(self.checkAndUpdateToken)
                theUrl = self.oauth_base_url + url
                # if we have an invitiation id, we need to add that to the query
                if self.invitation_id != "":
                    if "?" in theUrl:
                        theUrl = theUrl + "&invitationId=" + self.invitation_id
                    else:
                        theUrl = theUrl + "?invitationId=" + self.invitation_id
                try:
                    _LOGGER.debug(f"{method} {url} {theUrl}")
                    response = await self.asyncClient.request(
                        method,
                        theUrl,
                        json=json,
                        headers=self.oauth_headers,
                        timeout=self.timeout,
                    )
                except httpx.ReadTimeout:
                    raise TimeoutException()
                else:
                    _LOGGER.debug(f"{method} status {response.status_code}")
                    if response.status_code == 200:
                        return response.json()
                    elif response.status_code == 401:
                        raise WrongCredentials()
                    raise MyenergiException(response.status_code)
            else:
                _LOGGER.error("Trying to use OAuth without app credentials")

        # Use Digest Auth for director.myenergi.net and s18.myenergi.net
        else:
            # If base URL has not been set, make a request to director to fetch it
            if self.base_url is None or self.do_query_asn:
                _LOGGER.debug("Get Myenergi base url from director")
                try:
                    directorUrl = self.director_url + "/cgi-jstatus-E"
                    response = await self.asyncClient.get(
                        directorUrl,
                        auth=self.auth,
                        headers=self.headers,
                        timeout=self.timeout,
                    )
                except Exception as err:
                    _LOGGER.error("Myenergi server request problem")
                    _LOGGER.debug(sys.exc_info()[0])
                    if self.base_url is None:
                        # No server known yet, so there is nothing to send the request to
                        raise MyenergiException("DIRECTOR_UNREACHABLE") from err
                else:
                    self._checkMyenergiServerURL(response)
                    # A 401 is left to the server, which answers it as WrongCredentials
                    if response.status_code > 299 and response.status_code != 401:
                        raise MyenergiException(response.status_code)
                    self.do_query_asn = False
            theUrl = self.base_url + url
            try:
                _LOGGER.debug(f"{method} {url} {theUrl}")
                response = await self.asyncClient.request(
                    method,
                    theUrl,
                    auth=self.auth,
                    headers=self.headers,
                    timeout=self.timeout,
                    json=json,
                )
            except httpx.ReadTimeout:
                # Make sure to query for ASN next request, might be a server problem
                self.do_query_asn = True
                raise TimeoutException()
            else:
                _LOGGER.debug(f"GET status {response.status_code}")
                self._checkMyenergiServerURL(response)
                if response.status_code == 200:
                    return response.json()
                elif response.status_code == 401:
                    raise WrongCredentials()
                # Make sure to query for ASN next request, might be a server problem
                self.do_query_asn = True
                raise MyenergiException(response.status_code)

    async def get(self, url, data=None, oauth=False):
        return await self.send("GET", url, data, oauth)

    async def post(self, url, data=None, oauth=False):
        return await self.send("POST", url, data, oauth)

    async def put(self, url, data=None, oauth=False):
        return await self.send("PUT", url, data, oauth)

    async def delete(self, url, data=None, oauth=False):
        return await self.send("DELETE", url, data, oauth)
