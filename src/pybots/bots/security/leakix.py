# -*- coding: UTF-8 -*-
"""Bot dedicated to LeakIX.

"""
from ._common import *
from ...apis import LeakIXAPI


__all__ = ["LeakIXBot"]


class LeakIXBot(BulkMixin, LeakIXAPI):
    """
    Class for checking multiple hosts and domains using LeakIX.

    :param apikey: API key (free)
    :param kwargs: JSONBot / API keyword-arguments
    """
    def __check(self, function, items):
        """
        Only keep the items with at least a service or a leak.
        """
        def _check(item):
            r = function(item)
            return r if r['services'] or r['leaks'] else None
        return self._bulk(_check, items)

    def domains_from_file(self, path):
        """
        Check a list of domains from a given file.

        :param path: path to the file with the list of domains
        :return:     dictionary of the services and leaks by domain
        """
        return self.domains_from_list(*read_items(path))

    def domains_from_list(self, *domains):
        """
        Check a list of domains from the given arguments.

        :param domains: list of domains
        :return:        dictionary of the services and leaks by domain
        """
        return self.__check(self.domain, domains)

    def hosts_from_file(self, path):
        """
        Check a list of IP addresses from a given file.

        :param path: path to the file with the list of IP addresses or networks (in CIDR notation)
        :return:     dictionary of the services and leaks by IP address
        """
        return self.hosts_from_list(*read_items(path))

    def hosts_from_list(self, *ips):
        """
        Check a list of IP addresses from the given arguments.

        :param ips: list of IP addresses or networks (in CIDR notation)
        :return:    dictionary of the services and leaks by IP address
        """
        return self.__check(self.host, expand(ips))
