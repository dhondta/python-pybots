# -*- coding: UTF-8 -*-
"""Bot dedicated to SecurityTrails.

"""
from ._common import *
from ...apis import SecurityTrailsAPI


__all__ = ["SecurityTrailsBot"]


class SecurityTrailsBot(BulkMixin, SecurityTrailsAPI):
    """
    Class for listing the host names of multiple domains and their past addresses using SecurityTrails.

    :param apikey: API key
    :param kwargs: JSONBot / API keyword-arguments
    """
    def addresses_from_file(self, path):
        """
        List the current and past IPv4 addresses of the hosts from a given file.

        :param path: path to the file with the list of host names
        :return:     dictionary of the addresses by host name
        """
        return self.addresses_from_list(*read_items(path))

    def addresses_from_list(self, *hosts):
        """
        List the current and past IPv4 addresses of the hosts from the given arguments.

        :param hosts: list of host names
        :return:      dictionary of the addresses by host name, with the dates and the organizations
        """
        def _addresses(host):
            addresses, page, pages = [], 1, 1
            while page <= pages:
                r = self.history.dns(host, "a", page)
                addresses.extend({'IP': v['ip'], 'First seen': record.get('first_seen') or "",
                                  'Last seen': record.get('last_seen') or "",
                                  'Organizations': record.get('organizations') or []}
                                 for record in r.get('records') or [] for v in record.get('values') or [] if v.get('ip'))
                page, pages = page + 1, r.get('pages') or 1
            return addresses
        return self._bulk(_addresses, hosts)

    def names_from_file(self, path):
        """
        List the host names of the domains from a given file.

        :param path: path to the file with the list of domains
        :return:     dictionary of the host names by domain
        """
        return self.names_from_list(*read_items(path))

    def names_from_list(self, *domains):
        """
        List the host names of the domains from the given arguments.

        :param domains: list of domains
        :return:        dictionary of the host names by domain
        """
        return self._bulk(lambda domain: sorted(self.subdomains(domain)), domains)
