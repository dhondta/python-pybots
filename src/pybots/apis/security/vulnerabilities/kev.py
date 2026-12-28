# -*- coding: UTF-8 -*-
"""API client dedicated to the catalog of Known Exploited Vulnerabilities (KEV) of the CISA.

"""
from .._common import *
from ....core.utils.api import *


__all__ = ["KEVAPI"]


class KEVAPI(ServiceMixin, SearchAPI):
    """
    Class for getting and searching the catalog of the vulnerabilities known to be exploited.

    Reference: https://www.cisa.gov/known-exploited-vulnerabilities-catalog

    :param kwargs: JSONBot / API keyword-arguments
    """
    url = "https://www.cisa.gov"

    def __init__(self, **kwargs):
        super(KEVAPI, self).__init__(None, **kwargs)

    @cache(3600)
    def _request(self):
        """
        Get the whole catalog.
        """
        r = self._fetch("/sites/default/files/feeds/known_exploited_vulnerabilities.json")
        self._json = {'data': r['vulnerabilities']}
        return self._json

    @apicall
    def catalog(self):
        """
        List all the known exploited vulnerabilities.
        """
        return self._request()['data']

    @apicall
    def entries(self, *cves):
        """
        Get the entries of the given vulnerabilities.

        :param cves: CVE identifiers
        :return:     dictionary of the entries by CVE identifier, without those that are not in the catalog
        """
        ids, catalog = {c: cve_id(c) for c in cves}, {v['cveID']: v for v in self._request()['data']}
        return {c: catalog[id] for c, id in ids.items() if id in catalog}

    @apicall
    def search(self, query):
        """
        Search for something in the catalog, e.g. a vendor or a product.

        :param query: anything to be searched for
        """
        self._request()
        return self._search(query)
