# -*- coding: UTF-8 -*-
"""API clients dedicated to abuse.ch (URLhaus and ThreatFox).

"""
import re

from .._common import *
from ....core.utils.api import *


__all__ = ["ThreatFoxAPI", "URLhausAPI"]


class _AbuseCHAPI(ServiceMixin, API):
    """
    Base class for the API's of abuse.ch.

    :param apikey: Auth-Key (free, from https://auth.abuse.ch)
    :param kwargs: JSONBot / API keyword-arguments
    """
    def __init__(self, apikey=None, **kwargs):
        super(_AbuseCHAPI, self).__init__(apikey, **kwargs)
        self._check_apikey("missing Auth-Key")

    def _request(self, reqpath, method="POST", empty=None, aheaders=None, **kwargs):
        """
        Generic request method, adding the Auth-Key and checking the status of the query.

        :param empty: what to return when there is no result
        """
        r = self._fetch(reqpath, method, aheaders=dict(aheaders or {}, **{'Auth-Key': self._api_key}), **kwargs)
        status = r.get('query_status')
        if status in ["no_result", "no_results"]:
            return empty
        if status != "ok":
            raise APIError(status or "unexpected response")
        return r


class ThreatFoxAPI(_AbuseCHAPI):
    """
    Class for communicating with the API of ThreatFox, which lists indicators of compromise (IOC).

    Reference: https://threatfox.abuse.ch/api/
    """
    url = "https://threatfox-api.abuse.ch"

    def __query(self, name, **params):
        """
        Send a query and return its list of IOC's.
        """
        return self._request("/api/v1/", json=dict(params, query=name), empty={'data': []})['data']

    @apicall
    @cache(3600)
    def iocs(self, days=3):
        """
        List the recent indicators of compromise.

        :param days: number of days (from 1 to 7)
        """
        if not 1 <= days <= 7:
            raise ValueError("Bad number of days (should be between 1 and 7)")
        return self.__query("get_iocs", days=days)

    @apicall
    @cache(3600)
    def search(self, term, exact=False):
        """
        Search for an indicator of compromise.

        :param term:  what to search for, e.g. an IP address, a domain or a URL
        :param exact: only return the indicators that are equal to the term
        """
        return self.__query("search_ioc", search_term=term, exact_match=exact)

    @apicall
    @cache(3600)
    def hash(self, value):
        """
        Search for the indicators of compromise related to a file.

        :param value: MD5 or SHA-256 hash of the file
        """
        return self.__query("search_hash", hash=value)


class URLhausAPI(_AbuseCHAPI):
    """
    Class for communicating with the API of URLhaus, which lists the URL's that distribute malware.

    Reference: https://urlhaus-api.abuse.ch
    """
    url = "https://urlhaus-api.abuse.ch"

    def __lookup(self, reqpath, **data):
        """
        Look something up ; contrary to ThreatFox, the parameters are to be sent as a form.
        """
        return self._request(reqpath, data=data, empty={}, aheaders={'Content-Type': "application/x-www-form-urlencoded"})

    @apicall
    @cache(3600)
    def lookup_host(self, host):
        """
        Get the malicious URL's of a host.

        :param host: IP address, host name or domain name
        :return:     dictionary with the information, empty if the host is not listed
        """
        return self.__lookup("/v1/host/", host=host)

    @apicall
    @cache(3600)
    def lookup_payload(self, hash):
        """
        Get information about a file distributed by malicious URL's.

        :param hash: MD5 or SHA-256 hash of the file
        """
        if not re.match(r"^([0-9a-fA-F]{32}|[0-9a-fA-F]{64})$", hash):
            raise ValueError("Bad MD5 or SHA-256 hash")
        return self.__lookup("/v1/payload/", **{["sha256_hash", "md5_hash"][len(hash) == 32]: hash})

    @apicall
    @cache(3600)
    def lookup_url(self, url):
        """
        Get information about a URL.

        :param url: URL
        """
        return self.__lookup("/v1/url/", url=url)

    @apicall
    @cache(300)
    def recent(self, limit=100):
        """
        List the last malicious URL's.

        :param limit: maximum number of URL's (up to 1000)
        """
        if not 1 <= limit <= 1000:
            raise ValueError("Bad limit (should be between 1 and 1000)")
        return self._request("/v1/urls/recent/limit/%d/" % limit, "GET", empty={'urls': []})['urls']
