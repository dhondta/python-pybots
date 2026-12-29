# -*- coding: UTF-8 -*-
"""API client dedicated to Pulsedive.

"""
from .._common import *
from ....core.utils.api import *



__all__ = ["PulsediveAPI"]


class PulsediveAPI(ServiceMixin, API):
    """
    Class for communicating with the API of Pulsedive, which rates the risk of indicators of compromise.

    Reference: https://docs.pulsedive.com/api/overview
    Note:      The requests are limited per second, day and month, even more without API key.

    :param apikey: API key (optional)
    :param kwargs: JSONBot / API keyword-arguments
    """
    url = "https://pulsedive.com"

    def __init__(self, apikey=None, **kwargs):
        super(PulsediveAPI, self).__init__(apikey, **kwargs)

    @time_throttle(1.1)
    def _request(self, reqpath, missing=None, **params):
        """
        Generic request method, adding the API key, which this service only accepts as a parameter.
        """
        if self._api_key:
            params['key'] = self._api_key
        return self._fetch(reqpath, missing=missing, params=params)

    @apicall
    @cache(3600)
    def indicator(self, value):
        """
        Get an indicator, with its risk and the related threats and feeds.

        :param value: IP address, domain name or URL
        :return:      dictionary with the information, empty if the indicator is unknown
        """
        return self._request("/api/indicator.php", {}, indicator=value)

    @apicall
    @cache(3600)
    def search(self, query, type="indicators", limit=None):
        """
        Search for indicators or threats.

        :param query: query, e.g. "type=domain and risk=high and threat=ryuk"
        :param type:  what to search for (indicators or threats)
        :param limit: maximum number of results (default: the one of the plan)
        """
        if type not in ["indicators", "threats"]:
            raise ValueError("Bad type (should be indicators or threats)")
        params = {'limit': limit} if limit else {}
        return self._request("/api/explore.php", q=query, type=type, **params)['results']

    @apicall
    @cache(3600)
    def threat(self, name):
        """
        Get a threat, e.g. a malware family or a threat actor.

        :param name: name of the threat, e.g. "Zeus"
        :return:     dictionary with the information, empty if the threat is unknown
        """
        return self._request("/api/threat.php", {}, threat=name)
