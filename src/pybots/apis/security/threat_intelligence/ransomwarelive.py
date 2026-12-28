# -*- coding: UTF-8 -*-
"""API client dedicated to Ransomware.live.

"""
import re
from urllib.parse import quote

from .._common import *
from ....core.utils.api import *


__all__ = ["RansomwareLiveAPI"]


class RansomwareLiveAPI(ServiceMixin, API):
    """
    Class for communicating with the API v2 of Ransomware.live, which lists the victims claimed by the ransomware groups.

    Reference: https://api.ransomware.live/apidocs
    Note:      The requests are limited to 1 per minute per endpoint. This API is for personal use only, not for corporate or
                business use.

    :param kwargs: JSONBot / API keyword-arguments
    """
    url = "https://api.ransomware.live"

    def __init__(self, **kwargs):
        super(RansomwareLiveAPI, self).__init__(None, **kwargs)

    @time_throttle(61)
    def _request(self, reqpath):
        """
        Request method for the endpoints with an argument, hence that can be requested multiple times in a row.
        """
        return self._fetch(reqpath, missing=[])

    @apicall
    @cache(3600)
    def country(self, code):
        """
        List the victims of a country.

        :param code: country code, e.g. "BE"
        """
        if not re.match(r"^[a-zA-Z]{2}$", code):
            raise ValueError("Bad country code")
        return self._request("/v2/countryvictims/" + code.upper())

    @apicall
    @cache(3600)
    def groups(self):
        """
        List the ransomware groups.
        """
        return self._fetch("/v2/groups")

    @apicall
    @cache(3600)
    def recent(self):
        """
        List the last 100 victims.
        """
        return self._fetch("/v2/recentvictims")

    @apicall
    @cache(3600)
    def search(self, keyword):
        """
        Search for victims.

        :param keyword: keyword, e.g. the name or the domain of an organization
        """
        return self._request("/v2/searchvictims/" + quote(keyword.strip(), safe=""))
