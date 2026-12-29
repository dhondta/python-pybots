# -*- coding: UTF-8 -*-
"""API client dedicated to PublicWWW.

"""
from .._common import *
from ....core.utils.api import *



__all__ = ["PublicWWWAPI"]


class PublicWWWAPI(ServiceMixin, API):
    """
    Class for communicating with the API of PublicWWW, a search engine for the source code of the websites.

    Reference: https://publicwww.com/docs/api/
    Note:      The searches require a paid plan and are limited to 10 per minute.

    :param token:  API token
    :param kwargs: JSONBot / API keyword-arguments
    """
    url = "https://api.publicwww.com"

    def __init__(self, token=None, **kwargs):
        super(PublicWWWAPI, self).__init__(token, **kwargs)
        self._check_apikey("missing API token")

    def _request(self, reqpath, method="GET", **kwargs):
        """
        Generic request method, adding the token.
        """
        return self._fetch(reqpath, method, aheaders={'Authorization': "Bearer " + self._api_key}, **kwargs)

    @time_throttle(60, requests=10)
    def __search(self, **data):
        """
        Send a search ; contrary to the information about the account, the rate of the searches is limited.
        """
        return self._request("/v1/search", "POST", json=data)

    @apicall
    @cache(300)
    def account(self):
        """
        Get the plan, the quota and the limits of the account.
        """
        return self._request("/v1/account")

    @apicall
    @cache(3600)
    def search(self, query, page=1, per_page=100, snippets=False):
        """
        Search for the websites whose source code matches a query, the most popular first.

        :param query:    query, e.g. '"angular.min.js"' (with double quotes for an exact match), or list of
                          queries that must all match, e.g. ['"angular.min.js"', "site:be"]
        :param page:     page number
        :param per_page: number of results per page (its maximum depends on the plan)
        :param snippets: include the matching source code
        :return:         dictionary with the 'results' and their 'total' number
        """
        if len(query) == 0:
            raise ValueError("No query given")
        query = query if isinstance(query, str) else list(query)
        r = self.__search(query=query, page=page, per_page=per_page, snippets=bool(snippets))
        if r.get('truncated') or r.get('index_complete') is False:
            self._logger.warning("Some results are missing")
        return r
