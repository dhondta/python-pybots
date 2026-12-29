# -*- coding: UTF-8 -*-
"""Bot dedicated to ZoomEye.

"""
from ._common import *
from ...apis import ZoomEyeAPI


__all__ = ["ZoomEyeBot"]


class ZoomEyeBot(BulkMixin, ZoomEyeAPI):
    """
    Class for checking multiple hosts using ZoomEye.

    :param apikey: API key
    :param kwargs: JSONBot / API keyword-arguments
    """
    def __summary(self, ip):
        """
        Summarize the information about a host.
        """
        fields = ["ip", "port", "service", "product", "hostname", "country.name"]
        r = self.search('ip="%s"' % ip, page_size=100, fields=fields)
        services = r.get('data') or []
        if len(services) == 0:
            return
        if (r.get('total') or 0) > len(services):
            self._logger.warning("Only the first {} services are listed for {}".format(len(services), ip))
        ports = sorted({(int(s['port']), s.get('service') or "unknown") for s in services})
        values = lambda field: ", ".join(sorted({s[field] for s in services if s.get(field)}))
        return {'Ports': ", ".join("%d/%s" % p for p in ports), 'Software': values('product'),
                'Hostnames': values('hostname'), 'Country': values('country.name')}

    def hosts_from_file(self, path):
        """
        Check a list of IP addresses from a given file.

        :param path: path to the file with the list of IP addresses or networks (in CIDR notation)
        :return:     dictionary of the hosts that have open ports
        """
        return self.hosts_from_list(*read_items(path))

    def hosts_from_list(self, *ips):
        """
        Check a list of IP addresses from the given arguments.

        :param ips: list of IP addresses or networks (in CIDR notation)
        :return:    dictionary of the hosts that have open ports
        """
        return self._bulk(self.__summary, expand(ips))
