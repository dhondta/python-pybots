# -*- coding: UTF-8 -*-
"""Bot dedicated to InternetDB, the free database of Shodan.

"""
from ._common import *
from ...apis import InternetDBAPI


__all__ = ["InternetDBBot"]


class InternetDBBot(BulkMixin, InternetDBAPI):
    """
    Class for checking multiple hosts using InternetDB.

    :param kwargs: JSONBot / API keyword-arguments
    """
    def hosts_from_file(self, path):
        """
        Check a list of IP addresses from a given file.

        :param path: path to the file with the list of IP addresses or networks (in CIDR notation)
        :return:     dictionary of the known hosts
        """
        return self.hosts_from_list(*read_items(path))

    def hosts_from_list(self, *ips):
        """
        Check a list of IP addresses from the given arguments.

        :param ips: list of IP addresses or networks (in CIDR notation)
        :return:    dictionary of the known hosts, with their ports, host names, CPE's, tags and vulnerabilities
        """
        return self._bulk(self.host, expand(ips))
