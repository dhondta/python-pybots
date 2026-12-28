# -*- coding: UTF-8 -*-
"""API client dedicated to CIRT.net for searching for default credentials.

"""
from ....core.utils.api import *


__all__ = ["CIRTnetAPI"]


BAD_ENTRIES = []


class CIRTnetAPI(SearchAPI):
    """
    Class for communicating with the website of CIRT.net.
    
    Note: The website is protected by Cloudflare, which may reject the requests of the bot (403).
    
    :param kwargs: HTTPBot / API keyword-arguments
    """
    url = "https://cirt.net"
    
    def __init__(self, **kwargs):
        kwargs['kind'] = "http"
        super(CIRTnetAPI, self).__init__(None, **kwargs)
    
    @cache(86400)
    def _request(self, vendor):
        """
        CIRTnetAPI list get method for a defined vendor.
        """
        super(CIRTnetAPI, self)._request("/passwords/?vendor=%s" % urlencode(vendor), "get")
        if self._soup is None or self._response.status_code != 200:
            raise APIError("bad response", getattr(self._response, "status_code", None))
        self._json = {'data': []}  # fake the result of a JSON bot
        for table in self._soup.select("div.cirt-dp-vendor table"):
            row = {}
            for tr in table.find_all('tr'):
                th, td = tr.find('th'), tr.find('td')
                if th is None or td is None:  # separator between two entries
                    continue
                k, v = API._sanitize(th.text, td.text)
                if k == "product":
                    k = "name"
                    # each entry starts with its product
                    row = {}
                    self._json['data'].append(row)
                elif k == "pass":
                    k = "password"
                row[k] = v
        if len(self._json['data']) == 0:
            raise APIError("vendor '%s' does not exist" % vendor)
        return self._json
    
    @cache(86400)
    def _vendors(self):
        """
        CIRTnetAPI get method for the list of all vendors.
        """
        super(CIRTnetAPI, self)._request("/passwords/", "get")
        if self._soup is None or self._response.status_code != 200:
            raise APIError("bad response", getattr(self._response, "status_code", None))
        vendors = [a.text.strip() for a in self._soup.find_all('a', attrs={'class': "vendor-link"}) if a.text.strip()]
        if len(vendors) == 0:
            raise APIError("could not retrieve the list of vendors")
        return vendors
    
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
        Search for something in the CIRTnetAPI list.
        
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
        return super(CIRTnetAPI, self)._search(query)
    
    @property
    def vendors(self):
        """
        List of vendors
        """
        return self._vendors()

