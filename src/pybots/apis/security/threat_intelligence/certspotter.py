# -*- coding: UTF-8 -*-
"""API client dedicated to Cert Spotter.

"""
from .._common import *
from ....core.utils.api import *


__all__ = ["CertSpotterAPI"]


class CertSpotterAPI(ServiceMixin, API):
    """
    Class for communicating with the API of Cert Spotter, which searches the Certificate Transparency logs.

    Reference: https://sslmate.com/help/reference/ct_search_api_v1
    Note:      Without API key, the requests are limited, to 10 per minute and 100 per hour.

    :param apikey: API key (optional)
    :param kwargs: JSONBot / API keyword-arguments
    """
    url = "https://api.certspotter.com"

    def __init__(self, apikey=None, **kwargs):
        super(CertSpotterAPI, self).__init__(apikey, **kwargs)

    @time_throttle(60, requests=10)
    def _request(self, **params):
        """
        Generic request method, adding the API key.
        """
        headers = {'Authorization': "Bearer " + self._api_key} if self._api_key else {}
        return self._fetch("/v1/issuances", params=params, aheaders=headers)

    @apicall
    @cache(3600)
    def issuances(self, domain, after=None, subdomains=True, max_pages=10):
        """
        List the unexpired certificates issued for a domain, the first that were discovered first.

        :param domain:     domain name
        :param after:      identifier of the last known certificate, for getting the new ones only
        :param subdomains: include the certificates of the subdomains
        :param max_pages:  maximum number of requests ; when there are more pages, a warning is logged
        """
        params = {'domain': domain_name(domain), 'include_subdomains': str(bool(subdomains)).lower(),
                  'expand': ["dns_names", "issuer"]}
        certificates = []
        for _ in range(max_pages):
            if after:
                params['after'] = after
            page = self._request(**params)
            if len(page) == 0:
                return certificates
            certificates.extend(page)
            after = page[-1]['id']
        self._logger.warning("Only the first {} certificates are listed for {}".format(len(certificates), domain))
        return certificates
