# -*- coding: UTF-8 -*-
"""API client dedicated to the Open Source Vulnerabilities (OSV) database.

"""
from urllib.parse import quote

from .._common import *
from ....core.utils.api import *


__all__ = ["OSVAPI"]


class OSVAPI(ServiceMixin, API):
    """
    Class for communicating with the API of OSV, which lists the vulnerabilities of open source packages.

    Reference: https://google.github.io/osv.dev/api/

    :param kwargs: JSONBot / API keyword-arguments
    """
    url = "https://api.osv.dev"

    def __init__(self, **kwargs):
        super(OSVAPI, self).__init__(None, **kwargs)

    @apicall
    @cache(3600)
    def package(self, name, version=None, ecosystem="PyPI"):
        """
        List the vulnerabilities of a package.

        :param name:      name of the package
        :param version:   version of the package (default: any)
        :param ecosystem: ecosystem of the package, e.g. PyPI, npm, Go, Maven, crates.io, Debian:12
        """
        query, vulns = {'package': {'name': name, 'ecosystem': ecosystem}}, []
        if version is not None:
            query['version'] = version
        while True:
            r = self._fetch("/v1/query", "POST", json=query)
            vulns.extend(r.get('vulns', []))
            if not r.get('next_page_token'):
                return vulns
            query['page_token'] = r['next_page_token']

    @apicall
    @cache(3600)
    def vulnerability(self, id):
        """
        Get the details of a vulnerability.

        :param id: identifier, e.g. of a CVE, GHSA or PYSEC
        """
        return self._fetch("/v1/vulns/" + quote(str(id), safe=""))
