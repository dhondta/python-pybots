# -*- coding: UTF-8 -*-
"""Common features of the API's related to security.

"""
import re
from ipaddress import ip_address

from ...core.utils.api import *


__all__ = ["cve_id", "domain_name", "ip_address", "ServiceMixin"]


def cve_id(value):
    """
    Validate and normalize a CVE identifier.

    :param value: CVE identifier, e.g. "cve-2021-44228"
    :return:      normalized identifier, e.g. "CVE-2021-44228"
    """
    cve = str(value).strip().upper()
    if not re.match(r"^CVE-\d{4}-\d{4,19}$", cve):
        raise ValueError("Bad CVE identifier '{}'".format(value))
    return cve


def domain_name(value):
    """
    Validate and normalize a domain name.

    :param value: domain name, e.g. "Example.com"
    :return:      normalized domain name, e.g. "example.com"
    """
    domain = str(value).strip().lower().rstrip(".")
    try:
        ascii_domain = domain.encode("idna").decode()
    except UnicodeError:
        ascii_domain = ""
    if not re.match(r"^([a-z0-9_]([a-z0-9_-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}$", ascii_domain):
        raise ValueError("Bad domain name '{}'".format(value))
    return ascii_domain


class ServiceMixin(object):
    """
    Mixin adding to the API classes a request method that raises an APIError for any failure.
    """
    _timeout = 30  # seconds, as some services sometimes do not answer

    def _fetch(self, reqpath, method="GET", missing=None, raw=False, **kwargs):
        """
        Request a JSON object.

        :param reqpath: request path
        :param method:  HTTP method
        :param missing: what to return when the server responds that there is no such thing (404) instead of raising an error
        :param raw:     return the response itself, for the few requests whose response is not a JSON object
        :param kwargs:  request parameters
        :return:        JSON object
        """
        kwargs.setdefault('timeout', self._timeout)
        # NB: with a redirection, the headers holding the API key would be sent to the new location
        API._request(self, reqpath, method, verify=True, allow_redirects=not self._api_key, **kwargs)
        r = self._response
        if r is None:  # connection error or timeout, already logged by the bot
            raise APIError("No response from {}".format(self.url))
        if r.status_code == 404 and missing is not None:
            return missing
        if r.status_code >= 300:
            try:
                details = self._json
            except APIError:
                details = None
            message = r.headers.get('message') or r.reason
            if isinstance(details, dict):
                if isinstance(details.get('error'), dict):
                    details = details['error']
                errors = details.get('errors')
                if isinstance(errors, list) and len(errors) > 0 and isinstance(errors[0], dict):
                    details = errors[0]
                message = next((str(details[k]) for k in ["detail", "message", "error", "title", "query_status", "details"]
                                if details.get(k)), message)
            raise APIError(message, r.status_code)
        return r if raw else self._json
