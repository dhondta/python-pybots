# -*- coding: UTF-8 -*-
"""API client dedicated to PasswordsDatabase.com for searching for default credentials.

"""
from ....core.utils.api import *


__all__ = ["PasswordsDatabaseAPI"]


BAD_ENTRIES = ["FILE c:"]


class PasswordsDatabaseAPI(SearchAPI):
    """
    Class for communicating with the website of PasswordsDatabase.com.
    
    :param kwargs: HTTPBot / API keyword-arguments
    """
    url = "https://www.passwordsdatabase.com"
    
    def __init__(self, **kwargs):
        kwargs['kind'] = "http"
        super(PasswordsDatabaseAPI, self).__init__(None, **kwargs)
    
    @cache(86400)
    def _request(self, vendor):
        """
        PasswordsDatabaseAPI list get method for a defined vendor.
        """
        v = vendor.lower().replace("&", "_amp;")
        for c in " ./-()":
            v = v.replace(c, "_")
        v = re.sub(r"_+", "_", v)
        super(PasswordsDatabaseAPI, self)._request("/vendor/%s" % v, "get")
        if self._soup is None:
            raise APIError("bad URL")
        # NB: "Defaut" is the actual text of the page
        table = next((t for t in self._soup.find_all('table') if "Defaut Password List" in t.text), None)
        if table is None:
            raise APIError("could not retrieve the list of passwords for vendor '%s'" % vendor)
        if "No default password found" in table.find('td').text:
            raise APIError("either vendor '%s' does not exist or has no result" % vendor)
        row, self._json = {}, {'data': []}  # fake the result of a JSON bot
        for td in table.find_all('tr'):
            if td.find('h1') and td.find('h1').text == "Defaut Password List":
                continue
            if len(row) > 1:
                row = {}
            if td.find('h2'):
                if td.find('h2').text == "Navigation":
                    continue
                n = td.find('h2').text.split("-", 1)[1].replace("default password", "")
                if n.lower().lstrip().startswith(vendor.lower()):
                    n = n[n.lower().index(vendor.lower())+len(vendor)+1:]
                row['name'] = API._sanitize("", n)[1]
            else:
                for p in td.find_all('p'):
                    k, v = API._sanitize(p.find('span').text, p.text.split(":", 1)[1])
                    if k == "product":
                        continue
                    elif k == "method":
                        if v.lower() == "multi":
                            v = ""
                        v = list(filter(lambda x: x != "", map(lambda s: s.strip().lower(), v.split(","))))
                    row[k] = v
            if len(row) > 1:
                self._json['data'].append(row)
        return self._json
    
    @cache(86400)
    def _vendors(self):
        """
        PasswordsDatabaseAPI get method for the list of all vendors.
        """
        super(PasswordsDatabaseAPI, self)._request("/", "get")
        if self._soup is None:
            raise APIError("bad URL")
        # select the innermost table that holds the list
        tables = [t for t in self._soup.find_all('table') if "Vendors" in t.text]
        if len(tables) == 0:
            raise APIError("could not retrieve the list of vendors")
        t = tables[0]
        while True:
            st = next((x for x in t.find_all('table') if "Vendors" in x.text), None)
            if st is None:
                break
            t = st
        return [a.text for a in t.find_all('a')]
    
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
        Search for something in the PasswordsDatabaseAPI list.
        
        :param vendor: vendor name
        :param query: anything to be searched for in the list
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
        return super(PasswordsDatabaseAPI, self)._search(query)
    
    @property
    def vendors(self):
        """
        List of vendors
        """
        return self._vendors()

