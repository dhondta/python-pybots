# -*- coding: UTF-8 -*-
"""Bot dedicated to Cert Spotter.

"""
from datetime import datetime, timedelta, timezone

from ._common import *
from ...apis import CertSpotterAPI


__all__ = ["CertSpotterBot"]


class CertSpotterBot(BulkMixin, CertSpotterAPI):
    """
    Class for monitoring the certificates and the host names of multiple domains using Cert Spotter.

    :param apikey: API key (optional)
    :param kwargs: JSONBot / API keyword-arguments
    """
    def certificates_from_file(self, path, days=None):
        """
        List the certificates of the domains from a given file.

        :param path: path to the file with the list of domains
        :param days: only list the certificates that are valid for less than this number of days, i.e. the new ones
        :return:     dictionary of the certificates by domain
        """
        return self.certificates_from_list(*read_items(path), days=days)

    def certificates_from_list(self, *domains, days=None):
        """
        List the unexpired certificates of the domains from the given arguments.

        :param domains: list of domains
        :param days:    only list the certificates that are valid for less than this number of days, i.e. the new ones
        :return:        dictionary of the certificates by domain
        """
        start = None if days is None else datetime.now(timezone.utc) - timedelta(days=days)
        def _certificates(domain):
            return [{'id': c['id'], 'names': c['dns_names'], 'issuer': c['issuer'].get('friendly_name') or c['issuer']['name'],
                     'not_before': c['not_before'], 'not_after': c['not_after'], 'revoked': c.get('revoked')}
                    for c in self.issuances(domain)
                    if start is None or datetime.fromisoformat(c['not_before'].replace("Z", "+00:00")) >= start]
        return self._bulk(_certificates, domains)

    def names_from_file(self, path):
        """
        List the host names of the domains from a given file.

        :param path: path to the file with the list of domains
        :return:     dictionary of the host names by domain
        """
        return self.names_from_list(*read_items(path))

    def names_from_list(self, *domains):
        """
        List the host names of the domains from the given arguments, as found in their unexpired certificates.

        :param domains: list of domains
        :return:        dictionary of the host names by domain
        """
        def _names(domain):
            d = domain.strip().lower()
            return sorted({n for c in self.issuances(domain) for n in c['dns_names'] if n == d or n.endswith("." + d)})
        return self._bulk(_names, domains)
