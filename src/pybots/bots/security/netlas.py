# -*- coding: UTF-8 -*-
"""Bot dedicated to Netlas.

"""
from ._common import *
from ...apis import NetlasAPI


__all__ = ["NetlasBot"]


class NetlasBot(BulkMixin, NetlasAPI):
    """
    Class for checking multiple hosts using Netlas.

    :param apikey: API key (optional, but the anonymous requests are more limited)
    :param kwargs: JSONBot / API keyword-arguments
    """
    def __summary(self, host):
        """
        Summarize the information about a host.
        """
        r = self.host(host)
        ports = sorted({(p['port'], p.get('protocol') or "unknown") for p in r.get('ports') or []})
        if len(ports) == 0:
            return
        software = {t.get('fullname') or t['name'] for s in r.get('software') or [] for t in s.get('tag') or []}
        return {'Ports': ", ".join("%d/%s" % p for p in ports), 'Software': ", ".join(sorted(software)),
                'Organization': r.get('organization') or "", 'Hostnames': ", ".join(r.get('ptr') or [])}

    def hosts_from_file(self, path):
        """
        Check a list of hosts from a given file.

        :param path: path to the file with the list of IP addresses and domain names
        :return:     dictionary of the hosts that have open ports
        """
        return self.hosts_from_list(*read_items(path))

    def hosts_from_list(self, *hosts):
        """
        Check a list of hosts from the given arguments.

        :param hosts: list of IP addresses and domain names
        :return:      dictionary of the hosts that have open ports
        """
        return self._bulk(self.__summary, hosts)
