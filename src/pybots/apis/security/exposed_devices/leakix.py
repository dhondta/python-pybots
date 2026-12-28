# -*- coding: UTF-8 -*-
"""API client dedicated to LeakIX.

"""
from .._common import *
from ....core.utils.api import *


__all__ = ["LeakIXAPI"]


class LeakIXAPI(ServiceMixin, API):
    """
    Class for communicating with the API of LeakIX, which lists exposed services and leaks.

    Reference: https://docs.leakix.net/docs/api/
    Note:      The requests are limited to about 1 per second.

    :param apikey: API key (free)
    :param kwargs: JSONBot / API keyword-arguments
    """
    url = "https://leakix.net"

    def __init__(self, apikey=None, **kwargs):
        super(LeakIXAPI, self).__init__(apikey, **kwargs)
        self._check_apikey()

    @time_throttle(1.1)
    def _request(self, reqpath, missing):
        """
        Generic request method, adding the API key.
        """
        return self._fetch(reqpath, missing=missing, aheaders={'api-key': self._api_key, 'Accept': "application/json"})

    def __events(self, reqpath):
        """
        Get the services and leaks from a request path.
        """
        r = self._request(reqpath, {})
        return {k: r.get(k.capitalize()) or [] for k in ["services", "leaks"]}

    @apicall
    @cache(3600)
    def domain(self, name):
        """
        Get the services and leaks related to a domain.

        :param name: domain name
        """
        return self.__events("/domain/" + domain_name(name))

    @apicall
    @cache(3600)
    def host(self, ip):
        """
        Get the services and leaks of a host.

        :param ip: IP address
        """
        return self.__events("/host/%s" % ip_address(ip))

    @apicall
    @cache(3600)
    def subdomains(self, name):
        """
        List the known subdomains of a domain.

        :param name: domain name
        """
        return self._request("/api/subdomains/" + domain_name(name), [])
