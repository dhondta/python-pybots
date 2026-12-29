# -*- coding: UTF-8 -*-
"""API client dedicated to WiGLE.

"""
import re

from .._common import *
from ....core.utils.api import *



__all__ = ["WiGLEAPI"]


class WiGLEAPI(ServiceMixin, API):
    """
    Class for communicating with the API of WiGLE, which maps the wireless networks.

    Reference: https://api.wigle.net/swagger
    Note:      The number of requests per day is limited, depending on the participation of the user. The free accounts are
                for non-commercial use only.

    :param api_name:  API name, from https://wigle.net/account
    :param api_token: API token
    :param kwargs:    JSONBot / API keyword-arguments
    """
    url = "https://api.wigle.net"

    def __init__(self, api_name=None, api_token=None, **kwargs):
        super(WiGLEAPI, self).__init__((api_name, api_token) if api_name and api_token else None, **kwargs)
        self._check_apikey("missing API name or token")

    @time_throttle(1)
    def _request(self, reqpath, **kwargs):
        """
        Generic request method, adding the credentials and checking that the query succeeded.
        """
        r = self._fetch(reqpath, auth=self._api_key, **kwargs)
        if r.get('success') is False:
            raise APIError(r.get('message') or "query failed")
        return r

    @apicall
    @cache(3600)
    def network(self, bssid):
        """
        Get a Wi-Fi network, with the places where it was observed.

        :param bssid: MAC address of the access point, e.g. "0A:2C:EF:3D:25:1B"
        :return:      dictionary with the information, empty if the network is unknown
        """
        if not re.match(r"^([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}$", bssid):
            raise ValueError("Bad MAC address '{}'".format(bssid))
        r = self._request("/api/v2/network/detail", params={'netid': bssid}, missing={'results': []})
        return next(iter(r.get('results') or []), {})

    @apicall
    @cache(3600)
    def search(self, search_after=None, **filters):
        """
        Search for Wi-Fi networks.

        :param search_after: position of the page, as given by 'searchAfter' in the previous results
        :param filters:      filters as documented in the reference, e.g. ssid="MyNetwork", ssidlike="My%", netid="0A:2C:EF",
                              country="BE", city="Brussels", or latrange1, latrange2, longrange1 and longrange2 for an area
        :return:             dictionary with the 'results' and their total number ('totalResults')
        """
        params = {k: str(v).lower() if isinstance(v, bool) else v for k, v in filters.items() if v is not None}
        if len(params) == 0:
            raise ValueError("No filter given")
        if search_after:
            params['searchAfter'] = search_after
        return self._request("/api/v2/network/search", params=params)
