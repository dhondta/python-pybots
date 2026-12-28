# -*- coding: UTF-8 -*-
"""Bot dedicated to abuse.ch.

"""
from ._common import *
from ...apis import ThreatFoxAPI, URLhausAPI


__all__ = ["AbuseCHBot"]


class AbuseCHBot(BulkMixin):
    """
    Class for checking whether some hosts are linked to malware, using both URLhaus and ThreatFox.

    :param apikey: Auth-Key (free, from https://auth.abuse.ch)
    :param urls:   dictionary of the URL's of the services ("threatfox" and/or "urlhaus"), for using other servers
    :param kwargs: JSONBot / API keyword-arguments
    """
    def __init__(self, apikey=None, urls=None, **kwargs):
        urls = urls or {}
        self.threatfox = ThreatFoxAPI(apikey, url=urls.get('threatfox'), **kwargs)
        self.urlhaus = URLhausAPI(apikey, url=urls.get('urlhaus'), **kwargs)
        self._logger = self.urlhaus._logger

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.threatfox.__exit__(*args)
        self.urlhaus.__exit__(*args)

    def __check(self, host):
        """
        Check a single host.
        """
        r = {'urls': self.urlhaus.lookup.host(host).get('urls') or [], 'iocs': [
            # the search returns any indicator that contains the term, e.g. 11.2.3.40 for 1.2.3.4
            i for i in self.threatfox.search(host) if _host(i['ioc']) == host or _host(i['ioc']).endswith("." + host)]}
        return r if r['urls'] or r['iocs'] else None

    def hosts_from_file(self, path):
        """
        Check a list of hosts from a given file.

        :param path: path to the file with the list of IP addresses, host names and domains
        :return:     dictionary of the malicious URL's and indicators of compromise by host, for those that are listed
        """
        return self.hosts_from_list(*read_items(path))

    def hosts_from_list(self, *hosts):
        """
        Check a list of hosts from the given arguments.

        :param hosts: list of IP addresses, host names and domains
        :return:      dictionary of the malicious URL's and indicators of compromise by host, for those that are listed
        """
        return self._bulk(self.__check, [h.strip().lower() for h in hosts])


def _host(ioc):
    """
    Get the host of an indicator of compromise, i.e. a domain, a URL or an IP address with a port.
    """
    return ioc.split("://")[-1].split("/")[0].split("@")[-1].split(":")[0].lower()
