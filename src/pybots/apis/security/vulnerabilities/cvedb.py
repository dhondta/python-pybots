# -*- coding: UTF-8 -*-
"""API client dedicated to CVEDB, the vulnerability database of Shodan.

"""
from .._common import *
from ....core.utils.api import *


__all__ = ["CVEDBAPI"]


class CVEDBAPI(ServiceMixin, API):
    """
    Class for communicating with the API of CVEDB. It provides the CVSS and EPSS scores of a vulnerability and whether it is
     known to be exploited with a single request.

    Reference: https://cvedb.shodan.io/docs

    :param kwargs: JSONBot / API keyword-arguments
    """
    url = "https://cvedb.shodan.io"

    def __init__(self, **kwargs):
        super(CVEDBAPI, self).__init__(None, **kwargs)

    @apicall
    @cache(3600)
    def cve(self, id):
        """
        Get the details of a vulnerability.

        :param id: CVE identifier
        """
        return self._fetch("/cve/" + cve_id(id))

    @apicall
    @cache(3600)
    def product(self, name, kev=False, limit=20):
        """
        List the vulnerabilities of a product, those that are the most likely to be exploited first.

        :param name:  name of the product, e.g. "nginx"
        :param kev:   only list those that are known to be exploited
        :param limit: maximum number of results
        """
        params = {'product': name, 'is_kev': str(bool(kev)).lower(), 'sort_by_epss': "true", 'limit': limit}
        return self._fetch("/cves", params=params)['cves']
