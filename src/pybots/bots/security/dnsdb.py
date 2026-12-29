# -*- coding: UTF-8 -*-
"""Bot dedicated to DNSDB.

"""
from ._common import *
from ...apis import DNSDBAPI


__all__ = ["DNSDBBot"]


class DNSDBBot(BulkMixin, DNSDBAPI):
    """
    Class for listing the host names of multiple domains and networks using DNSDB.

    :param apikey: API key
    :param kwargs: JSONBot / API keyword-arguments
    """
    @staticmethod
    def __names(records):
        """
        List the distinct host names of some records.
        """
        return sorted({r['rrname'].rstrip(".").replace("_WILDCARD_", "*") for r in records})

    def names_from_file(self, path, **kwargs):
        """
        List the host names of the domains from a given file.

        :param path: path to the file with the list of domains
        :return:     dictionary of the host names by domain
        """
        return self.names_from_list(*read_items(path), **kwargs)

    def names_from_ips(self, *ips, days=None, limit=1000):
        """
        List the host names that point, or have pointed, to the IP addresses from the given arguments.

        :param ips:   list of IP addresses or networks (in CIDR notation), with a single request for each
        :param days:  only list the names seen within this number of days
        :param limit: maximum number of records per IP address or network
        :return:      dictionary of the host names by IP address or network
        """
        return self._bulk(lambda ip: self.__names(self.rdata.ip(ip, days=days, limit=limit)), ips)

    def names_from_ips_file(self, path, **kwargs):
        """
        List the host names that point, or have pointed, to the IP addresses from a given file.

        :param path: path to the file with the list of IP addresses or networks (in CIDR notation)
        :return:     dictionary of the host names by IP address or network
        """
        return self.names_from_ips(*read_items(path), **kwargs)

    def names_from_list(self, *domains, days=None, limit=1000):
        """
        List the host names of the domains from the given arguments.

        :param domains: list of domains
        :param days:    only list the names seen within this number of days
        :param limit:   maximum number of records per domain
        :return:        dictionary of the host names by domain
        """
        return self._bulk(lambda domain: self.__names(self.rrset("*." + domain.strip(), days=days, limit=limit)), domains)
