# -*- coding: UTF-8 -*-
"""API client dedicated to InternetDB, the free database of Shodan.

"""
from .._common import *
from ....core.utils.api import *


__all__ = ["InternetDBAPI"]


class InternetDBAPI(ServiceMixin, API):
    """
    Class for communicating with the API of InternetDB. No API key is required.

    Reference: https://internetdb.shodan.io
    Note:      The database is updated weekly and is free for non-commercial use only.

    :param kwargs: JSONBot / API keyword-arguments
    """
    url = "https://internetdb.shodan.io"

    def __init__(self, **kwargs):
        super(InternetDBAPI, self).__init__(None, **kwargs)

    @time_throttle(1)
    def _request(self, reqpath):
        """
        Generic request method.
        """
        return self._fetch(reqpath, missing={})

    @apicall
    @cache(3600)
    def host(self, ip):
        """
        Get the open ports, host names, CPE's, tags and vulnerabilities of a host.

        :param ip: IP address
        :return:   dictionary with the information, empty if the host is unknown
        """
        return self._request("/%s" % ip_address(ip))
