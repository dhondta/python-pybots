# -*- coding: UTF-8 -*-
"""Bot for finding the registered domains that look like a given one, e.g. for phishing.

"""
import signal
import socket
import threading

from ._common import read_items


__all__ = ["LookalikeBot"]


def _dnstwist():
    """
    Import dnstwist (optional dependency), without letting it change the default timeout of the sockets.
    """
    timeout = socket.getdefaulttimeout()
    try:
        import dnstwist
    except ImportError:
        raise ImportError("dnstwist is required ; install it with: pip install pybots[lookalike]")
    finally:
        socket.setdefaulttimeout(timeout)
    return dnstwist


class LookalikeBot(object):
    """
    Class for finding the registered domains that look like some given ones. It relies on dnstwist and only makes DNS lookups.

    :param threads:     number of simultaneous DNS lookups
    :param nameservers: list of DNS servers (default: those of the system)
    """
    def __init__(self, threads=16, nameservers=None):
        self.__dnstwist = _dnstwist()
        self.nameservers = nameservers
        self.threads = threads

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def __search(self, domain, fuzzers):
        """
        Search for the lookalikes of a single domain.
        """
        params = {'domain': domain, 'registered': True, 'format': "null", 'threads': self.threads}
        if fuzzers:
            params['fuzzers'] = ",".join(fuzzers)
        if self.nameservers:
            params['nameservers'] = ",".join(self.nameservers)
        # in the main thread, dnstwist replaces the signal handlers
        signals = [signal.SIGINT, signal.SIGTERM] if threading.current_thread() is threading.main_thread() else []
        handlers = [(s, signal.getsignal(s)) for s in signals]
        try:
            found = self.__dnstwist.run(**params)
        finally:
            for s, handler in handlers:
                signal.signal(s, handler)
        return [d for d in found or [] if d['domain'] != domain]

    def lookalikes_from_file(self, path, fuzzers=None):
        """
        Find the lookalikes of the domains from a given file.

        :param path:    path to the file with the list of domains
        :param fuzzers: see lookalikes_from_list
        :return:        dictionary of the registered lookalikes by domain
        """
        return self.lookalikes_from_list(*read_items(path), fuzzers=fuzzers)

    def lookalikes_from_list(self, *domains, fuzzers=None):
        """
        Find the lookalikes of the domains from the given arguments.

        :param domains: list of domains
        :param fuzzers: list of the only algorithms to be used, for a faster search, e.g. "homoglyph" or "omission"
        :return:        dictionary of the registered lookalikes by domain, with their DNS records
        """
        found = {d: self.__search(d, fuzzers) for d in dict.fromkeys(d.strip().lower() for d in domains)}
        return {d: lookalikes for d, lookalikes in found.items() if len(lookalikes) > 0}
