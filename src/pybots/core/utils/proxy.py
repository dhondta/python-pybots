# -*- coding: UTF-8 -*-
"""Functions for getting addresses of public proxies.

"""
import random
import re
from pycountry import countries
from urllib.parse import urlparse

from .common import filter_sources
from ..protocols.http import HTTPBot


__all__ = __features__ = [
    "find_public_http_proxy", "find_public_http_proxies_list", "get_public_http_proxies_sources",
    "find_public_socks_proxy", "find_public_socks_proxies_list", "get_public_socks_proxies_sources",
]


def __filter_sources(protocol, netloc=None):
    """ Private function for getting the relevant classes of public proxies lists. """
    return [cls for cls, _ in filter_sources(*[(cls, cls.url) for cls in PROXY_SOURCES[protocol]], netloc=netloc)]


def __find_public_proxies_list(protocol, country=None, netloc=None, verbose=False):
    """ Private function for getting the proxies from the first source that provides some. """
    for cls in __filter_sources(protocol, netloc):
        source = cls(verbose=verbose)
        proxies = source.get(country=country) if source.enabled else []
        if len(proxies) > 0:
            return proxies
    return []


def __get_sources(protocol):
    """ Private function for listing the network locations of the sources. """
    return sorted(set(urlparse(cls.url).netloc for cls in PROXY_SOURCES[protocol]))


def get_public_http_proxies_sources():
    """ List the network locations of the sources of public HTTP proxies. """
    return __get_sources("http")


def get_public_socks_proxies_sources():
    """ List the network locations of the sources of public Socks proxies. """
    return __get_sources("socks")


def find_public_http_proxy(country=None, netloc=None, verbose=False):
    """
    Selection function for getting the address of a public HTTP proxy.

    :param country: origin country of the public proxy
    :param netloc:  network location of the source for public proxy lookup
    :param verbose: enable lookup bot's verbose mode
    :return:        public HTTP proxy address
    """
    proxies = find_public_http_proxies_list(country, netloc, verbose)
    return random.choice(proxies) if len(proxies) > 0 else None


def find_public_socks_proxy(country=None, netloc=None, verbose=False):
    """
    Selection function for getting the address of a public Socks proxy.

    :param country: origin country of the public proxy
    :param netloc:  network location of the source for public proxy lookup
    :param verbose: enable lookup bot's verbose mode
    :return:        public Socks proxy address
    """
    proxies = find_public_socks_proxies_list(country, netloc, verbose)
    return random.choice(proxies) if len(proxies) > 0 else None


def find_public_http_proxies_list(country=None, netloc=None, verbose=False):
    """
    Selection function for getting a list of public HTTP proxies list.

    :param country: origin country of the public proxy
    :param netloc:  network location of the source for public proxy lookup
    :param verbose: enable lookup bot's verbose mode
    :return:        list of public HTTP proxy addresses
    """
    return __find_public_proxies_list("http", country=country, netloc=netloc, verbose=verbose)


def find_public_socks_proxies_list(country=None, netloc=None, verbose=False):
    """
    Selection function for getting a list of public Socks proxies list.

    :param country: origin country of the public proxy
    :param netloc:  network location of the source for public proxy lookup
    :param verbose: enable lookup bot's verbose mode
    :return:        list of public Socks proxy addresses
    """
    return __find_public_proxies_list("socks", country=country, netloc=netloc, verbose=verbose)


class PublicProxyList(object):
    """
    Base class for a source of public proxies.

    :param test:    test whether the source is available
    :param verbose: enable lookup bot's verbose mode
    """
    def __init__(self, test=True, verbose=False):
        url = urlparse(getattr(self, "url", ""))
        if url.netloc == "":
            raise ValueError("Public proxy URL not set correctly")
        self.name = url.netloc.split('.')[-2].lower()
        self.base = "{}://{}".format(url.scheme, url.netloc)
        self.path = url.path
        self.verbose = verbose
        self.enabled = True
        if test:
            with HTTPBot(self.base, verbose=verbose) as bot:
                bot.get(timeout=10)
                self.enabled = bot.response is not None and bot.response.status_code == 200

    def get(self, *args, **kwargs):
        """
        Default method, returning empty list of proxies.
        """
        return []


class MyProxy(PublicProxyList):
    """
    Base class for the lists of my-proxy.com, whose entries are formatted as "[ip]:[port]#[country]".
    """
    protocol = None

    def get(self, country=None, *args, **kwargs):
        """
        Retrieve and parse the list of public proxies.
        
        :param country: public proxy hosting country, as a name or a code (i.e. "Belgium", "BE" or "BEL")
        :return:        list of available public proxies
        """
        if country is not None:
            try:
                country = countries.lookup(country).alpha_2
            except LookupError:
                raise ValueError("Bad country '{}'".format(country))
        # get the list from the Web page
        with HTTPBot(self.base, verbose=self.verbose) as bot:
            bot.get(self.path, timeout=10)
            soup = bot.soup
        # now collect proxy addresses and ports
        proxies = []
        for block in (soup.find_all('div', {'class': "list"}) if soup else []):
            for entry in block.get_text("\n").split("\n"):
                m = re.match(r"^\s*([0-9.]+:\d{1,5})#([A-Z]{2})\s*$", entry)
                if m and country in [None, m.group(2)]:
                    proxies.append("{}://{}".format(self.protocol, m.group(1)))
        return proxies


class MyProxyHttp(MyProxy):
    url = "https://www.my-proxy.com/free-proxy-list.html"
    protocol = "http"


class MyProxySocks4(MyProxy):
    url = "https://www.my-proxy.com/free-socks-4-proxy.html"
    protocol = "socks4"


class MyProxySocks5(MyProxy):
    url = "https://www.my-proxy.com/free-socks-5-proxy.html"
    protocol = "socks5"


PROXY_SOURCES = {
    'http':  [MyProxyHttp],
    'socks': [MyProxySocks4, MyProxySocks5],
}
