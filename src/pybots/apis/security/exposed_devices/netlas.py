# -*- coding: UTF-8 -*-
"""API client dedicated to Netlas.

"""
from .._common import *
from ....core.utils.api import *


__all__ = ["NetlasAPI"]


class NetlasAPI(ServiceMixin, API):
    """
    Class for communicating with the API of Netlas, a search engine for exposed devices.

    Reference: https://docs.netlas.io/automation/api/
    Note:      The free accounts are limited to 50 requests per day, for non-commercial use only.

    :param apikey: API key (optional, but the anonymous requests are more limited)
    :param kwargs: JSONBot / API keyword-arguments
    """
    url = "https://app.netlas.io"

    def __init__(self, apikey=None, **kwargs):
        super(NetlasAPI, self).__init__(apikey, **kwargs)

    @time_throttle(1)
    def _request(self, reqpath, **kwargs):
        """
        Generic request method, adding the API key.
        """
        headers = {'Authorization': "Bearer " + self._api_key} if self._api_key else {}
        return self._fetch(reqpath, aheaders=headers, **kwargs)

    @apicall
    @cache(3600)
    def host(self, host):
        """
        Get a summary about a host: ports, software, whois, related domains, ...

        :param host: IP address or domain name
        :return:     dictionary with the information, empty if the host is unknown
        """
        try:
            host = str(ip_address(host))
        except ValueError:
            host = domain_name(host)
        return self._request("/api/host/%s/" % host, missing={})

    @apicall
    @cache(3600)
    def search(self, query, start=0):
        """
        Search among the responses of the scanned services.

        :param query: query, e.g. "host:example.com" or "port:22"
        :param start: index of the first result, for getting the next ones
        """
        return [i['data'] for i in self._request("/api/responses/", params={'q': query, 'start': start})['items']]
