# -*- coding: UTF-8 -*-
"""Bot dedicated to GreyNoise.

"""
from ._common import *
from ...apis import GreyNoiseAPI


__all__ = ["GreyNoiseBot"]


class GreyNoiseBot(BulkMixin, GreyNoiseAPI):
    """
    Class for checking whether some addresses scan the Internet, which is a sign of compromise when these are yours.

    :param apikey: API key (optional)
    :param kwargs: JSONBot / API keyword-arguments
    """
    def __scanner(self, ip):
        """
        Get the information about an address if it was seen scanning the Internet.
        """
        r = self.community(ip)
        return r if r.get('noise') else None

    def scanners_from_file(self, path):
        """
        Check a list of IP addresses from a given file.

        :param path: path to the file with the list of IP addresses or networks (in CIDR notation)
        :return:     dictionary of the addresses that were seen scanning the Internet
        """
        return self.scanners_from_list(*read_items(path))

    def scanners_from_list(self, *ips):
        """
        Check a list of IP addresses from the given arguments.

        :param ips: list of IP addresses or networks (in CIDR notation)
        :return:    dictionary of the addresses that were seen scanning the Internet
        """
        return self._bulk(self.__scanner, expand(ips))
