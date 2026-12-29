# -*- coding: UTF-8 -*-
"""API client dedicated to ZoomEye.

"""
from base64 import b64encode

from .._common import *
from ....core.utils.api import *



__all__ = ["ZoomEyeAPI"]


class ZoomEyeAPI(ServiceMixin, API):
    """
    Class for communicating with the API v2 of ZoomEye, a search engine for exposed devices.

    Reference: https://www.zoomeye.ai/doc
    Note:      The results consume points.

    :param apikey: API key
    :param kwargs: JSONBot / API keyword-arguments
    """
    url = "https://api.zoomeye.ai"

    def __init__(self, apikey=None, **kwargs):
        super(ZoomEyeAPI, self).__init__(apikey, **kwargs)
        self._check_apikey()

    @time_throttle(1)
    def _request(self, reqpath, method="GET", **kwargs):
        """
        Generic request method, adding the API key and checking the code of the response.
        """
        r = self._fetch(reqpath, method, aheaders={'API-KEY': self._api_key}, **kwargs)
        if r.get('code') != 60000:
            raise APIError(r.get('message') or "unexpected response", r.get('code'))
        return r

    @apicall
    @cache(300)
    def account(self):
        """
        Get information about the account, including the remaining points.
        """
        return self._request("/v2/userinfo", "POST")['data']

    @apicall
    @cache(3600)
    def search(self, query, page=1, page_size=10, fields=None, sub_type="all", facets=None):
        """
        Search for hosts and websites.

        :param query:     query, e.g. 'title="cisco vpn"'
        :param page:      page number
        :param page_size: number of results per page (up to 10000)
        :param fields:    list of the fields to be returned (default: ip, port, domain and update_time)
        :param sub_type:  type of data (v4, v6, web or all)
        :param facets:    list of the fields for which statistics are to be returned, e.g. ["country", "port"]
        :return:          dictionary with the results ('data') and their total number ('total')
        """
        if sub_type not in ["v4", "v6", "web", "all"]:
            raise ValueError("Bad type of data (should be v4, v6, web or all)")
        if not 1 <= page_size <= 10000:
            raise ValueError("Bad page size (should be between 1 and 10000)")
        data = {'qbase64': b64encode(query.encode()).decode(), 'page': page, 'pagesize': page_size, 'sub_type': sub_type}
        for name, values in [('fields', fields), ('facets', facets)]:
            if values:
                data[name] = ",".join(values)
        return self._request("/v2/search", "POST", json=data)

    @apicall
    @cache(3600)
    def vulnerability(self, id):
        """
        Get a vulnerability, including the query for searching for the related products ('dork').

        :param id: CVE identifier
        """
        return self._request("/v2/vuldb/" + cve_id(id))['data']
