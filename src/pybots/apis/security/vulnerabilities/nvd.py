# -*- coding: UTF-8 -*-
"""API client dedicated to the National Vulnerability Database (NVD).

"""
from .._common import *
from ....core.utils.api import *


__all__ = ["NVDAPI"]


class NVDAPI(ServiceMixin, API):
    """
    Class for communicating with the API 2.0 of the NVD.

    Reference: https://nvd.nist.gov/developers/vulnerabilities
    Note:      The requests are limited to 5 per 30 seconds without API key and to 50 with a (free) one.

    :param apikey: API key (optional)
    :param kwargs: JSONBot / API keyword-arguments
    """
    url = "https://services.nvd.nist.gov"

    def __init__(self, apikey=None, **kwargs):
        super(NVDAPI, self).__init__(apikey, **kwargs)

    def __get(self, **params):
        """
        Generic request method.

        :param params: request parameters
        :return:       list of vulnerabilities
        """
        headers = {'apiKey': self._api_key} if self._api_key else {}
        return [v['cve'] for v in self._fetch("/rest/json/cves/2.0", params=params, aheaders=headers)['vulnerabilities']]

    @time_throttle(30, requests=50)
    def __get_with_key(self, **params):
        return self.__get(**params)

    @time_throttle(30, requests=5)
    def __get_without_key(self, **params):
        return self.__get(**params)

    def _request(self, **params):
        """
        Request method applying the relevant rate limit.
        """
        return (self.__get_with_key if self._api_key else self.__get_without_key)(**params)

    @apicall
    @cache(3600)
    def cve(self, id):
        """
        Get the details of a vulnerability.

        :param id: CVE identifier
        """
        id = cve_id(id)
        found = self._request(cveId=id)
        if len(found) == 0:
            raise APIError("{} not found".format(id), 404)
        return found[0]

    @apicall
    @cache(3600)
    def search(self, keywords, limit=20, start=0):
        """
        Search for vulnerabilities by keywords, all of them having to be in the description.

        :param keywords: keywords, separated by spaces
        :param limit:    maximum number of results (up to 2000)
        :param start:    index of the first result, for getting the next ones
        """
        if not 1 <= limit <= 2000:
            raise ValueError("Bad limit (should be between 1 and 2000)")
        return self._request(keywordSearch=keywords, resultsPerPage=limit, startIndex=start)
