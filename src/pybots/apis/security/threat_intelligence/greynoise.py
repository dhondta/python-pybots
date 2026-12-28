# -*- coding: UTF-8 -*-
"""API client dedicated to GreyNoise.

"""
from .._common import *
from ....core.utils.api import *


__all__ = ["GreyNoiseAPI"]


class GreyNoiseAPI(ServiceMixin, API):
    """
    Class for communicating with the community API of GreyNoise, which knows the addresses that scan the Internet.

    Reference: https://docs.greynoise.io/docs/using-the-greynoise-community-api
    Note:      The number of free searches per week is very limited.

    :param apikey: API key (optional)
    :param kwargs: JSONBot / API keyword-arguments
    """
    url = "https://api.greynoise.io"

    def __init__(self, apikey=None, **kwargs):
        super(GreyNoiseAPI, self).__init__(apikey, **kwargs)

    @apicall
    @cache(86400)
    def community(self, ip):
        """
        Tell whether an address was seen scanning the Internet ('noise') or belongs to a common service ('riot').

        :param ip: IP address
        """
        ip = str(ip_address(ip))
        headers = {'key': self._api_key} if self._api_key else {}
        return self._fetch("/v3/community/" + ip, missing={'ip': ip, 'noise': False, 'riot': False}, aheaders=headers)
