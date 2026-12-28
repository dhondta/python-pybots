# -*- coding: UTF-8 -*-
"""API client dedicated to RouterPassword.com for searching for default credentials.

"""
import simplejson
from urllib.parse import urlparse

from ....core.utils.api import *


__all__ = ["RouterPasswordsAPI"]


BAD_ENTRIES = []


class RouterPasswordsAPI(SearchAPI):
    """
    Class for communicating with the website of RouterPassword.com.
    
    :param kwargs: HTTPBot / API keyword-arguments
    """
    url = "https://www.routerpasswords.com"
    
    def __init__(self, **kwargs):
        kwargs['kind'] = "http"
        super(RouterPasswordsAPI, self).__init__(None, **kwargs)
    
    @cache(86400)
    def _request(self, vendor):
        """
        RouterPasswordsAPI list get method for a defined vendor.
        """
        if vendor in BAD_ENTRIES:
            raise APIError("vendor '%s' is irrelevant" % vendor)
        paths = {name.lower(): path for name, path in self._vendors().items()}
        if vendor.lower() not in paths:
            raise APIError("vendor '%s' does not exist" % vendor)
        super(RouterPasswordsAPI, self)._request(paths[vendor.lower()], "get")
        table = self._soup.find('table', attrs={'class': "rp-table"}) if self._soup else None
        if table is None:
            raise APIError("could not retrieve the list of passwords for vendor '%s'" % vendor)
        self._json = {'data': []}  # fake the result of a JSON bot
        self.headers = [th.text for th in table.find('thead').find_all('th')]
        for tr in table.find('tbody').find_all('tr'):
            row = {}
            for k, td in zip(self.headers, tr.find_all('td')):
                # e.g. "no password set" or "leave blank"
                empty = td.find(attrs={'class': "rp-val--empty"}) is not None
                # the other cells also contain a "Copy" button
                val = td.find(attrs={'class': "rp-val__text"}) or td
                k, v = API._sanitize(k, "" if empty else val.text)
                if k == "model":
                    k = "name"
                elif k == "protocol":
                    v = [] if v in ["", "MULTI"] else [s.strip().lower() for s in v.split(",")]
                row[k] = v
            if len(row) > 0:
                self._json['data'].append(row)
        return self._json
    
    @cache(86400)
    def _vendors(self):
        """
        RouterPasswordsAPI get method for all the vendors, with the path to their page.
        """
        super(RouterPasswordsAPI, self)._request("/", "get")
        if self._soup is None:
            raise APIError("bad URL")
        # the list used by the search field of the home page is formatted as [{"n": name, "u": URL, "c": count}, ...]
        for script in self._soup.find_all('script', attrs={'type': "application/json"}):
            try:
                return {v['n']: urlparse(v['u']).path for v in simplejson.loads(script.string or "")}
            except (KeyError, TypeError, ValueError):
                continue
        raise APIError("could not retrieve the list of vendors")
    
    @apicall
    def credentials(self, vendor):
        """
        Search for default credentials for a given vendor.
        
        :param vendor: vendor name
        """
        if vendor in BAD_ENTRIES:
            raise APIError("vendor '%s' is irrelevant" % vendor)
        return self._request(vendor)
    
    @apicall
    def search(self, query, vendor=None):
        """
        Search for something in the RouterPassword list.
        
        :param query: anything to be searched for in the list
        :param vendor: vendor name
        """
        data = {'data': []}
        for v in (self.vendors if vendor is None else [vendor]):
            try:
                rows = self.credentials(v)['data']
            except APIError:
                if vendor is not None:
                    raise
                continue
            data['data'].extend(dict(row, vendor=v) for row in rows)
        self._json = data
        return super(RouterPasswordsAPI, self)._search(query)
    
    @property
    def vendors(self):
        """
        List of vendors
        """
        return list(self._vendors())

