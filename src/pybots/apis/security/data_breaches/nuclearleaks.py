# -*- coding: UTF-8 -*-
"""API client dedicated to NuclearLeaks.

"""
from datetime import datetime

from ....core.utils.api import *


__all__ = ["NuclearLeaksAPI"]


class NuclearLeaksAPI(SearchAPI):
    """
    Class for communicating with the website of NuclearLeaks.
    
    Note: The domain name of the website does not resolve anymore.
    
    :param kwargs: HTTPBot / API keyword-arguments
    """
    url = "https://nuclearleaks.com"
    
    def __init__(self, **kwargs):
        kwargs['kind'] = "http"
        super(NuclearLeaksAPI, self).__init__(None, **kwargs)
        self._request()
    
    @cache(86400)
    def _request(self):
        """
        Nuclear Leaks list get method.
        """
        super(NuclearLeaksAPI, self)._request("/", "get")
        if self._response is None or self._response.status_code != 200:
            raise APIError("could not retrieve the list of Nuclear Leaks")
        table = self._soup.find('table', id="breaches-table")
        if table is None:
            raise APIError("could not find the list of Nuclear Leaks")
        self.headers = [th.text.lower().replace(" ", "_") for th in table.find('thead').find_all('th')]
        self._json = {'data': []}  # fake the result of a JSON bot
        for tr in table.find('tbody').find_all('tr'):
            row = {}
            for i, td in enumerate(tr.find_all('td')):
                k = self.headers[i].rstrip("?")
                row[k] = int(td.text.replace(",", "")) if k == "entries" else td.text
                if k == "dump_date":
                    t = td.text
                    row['year'] = int(t.split("-")[0]) if t != "" else datetime.now().year
            self._json['data'].append(row)
        return self._json
    
    @apicall
    def search(self, query):
        """
        Search for something in the Nuclear Leaks list.
        
        :param query: anything to be searched for in the list
        """
        self._request()
        return super(NuclearLeaksAPI, self)._search(query)

