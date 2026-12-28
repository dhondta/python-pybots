# -*- coding: UTF-8 -*-
"""API client dedicated to DeHashed.

"""
from tinyscript.helpers.data.types import *

from ....core.utils.api import *


__all__ = ["DeHashedAPI"]


class DeHashedAPI(API):
    """
    Class for communicating with the API v2 of DeHashed.
    
    Reference: https://app.dehashed.com/documentation/api
    Note:      All API methods are rate-limited to 5 requests/second.
    
    :param account: email address of the account ; no longer used by the API v2, kept for backward-compatibility
    :param api_key: API key
    :param kwargs:  JSONBot / API keyword-arguments
    """
    url = "https://api.dehashed.com"
    
    def __init__(self, account=None, api_key=None, **kwargs):
        self.__validate(email=account)
        self.balance = None
        super(DeHashedAPI, self).__init__(api_key, **kwargs)
        self._check_apikey()
    
    def __validate(self, **kwargs):
        """
        Private generic validation function for API arguments.
        """
        for k, v in kwargs.items():
            if v is None:
                continue
            if k == "domain":
                domain_name(v)
            elif k == "email":
                email_address(v)
            elif k in ["page", "size"]:
                positive_int(v, False)
                if k == "size" and v > 10000:
                    raise ValueError("value exceeding maximum allowed (10000)")
    
    @time_throttle(1, requests=5)
    def _request(self, query, page=None, size=None):
        """
        Generic search method.

        :param query: search query
        :param page:  page number
        :param size:  number of results per page
        """
        data = {'query': query, 'page': page or 1, 'size': size or 100}
        super(DeHashedAPI, self)._request("/v2/search", "post", json=data, aheaders={'Dehashed-Api-Key': self._api_key})
        r = self._json
        if self._response.status_code != 200 or not isinstance(r, dict) or r.get('error'):
            message = (r.get('error') or r.get('message')) if isinstance(r, dict) else None
            raise APIError(message or self._response.reason, self._response.status_code)
        self.balance = r.get('balance', self.balance)
        return r.get('entries') or []
    
    @apicall
    @cache(300)
    def search(self, query, page=None, size=None):
        """
        Search for anything in the remote database.
        
        :param query: search query, e.g. 'username:"test"'
        :param page:  page number
        :param size:  number of results per page (default: 100, maximum: 10000)
        """
        self.__validate(page=page, size=size)
        return self._request(query, page, size)
    
    @apicall
    @cache(300)
    def search_account(self, email, page=None, size=None):
        """
        Search for a given account in the remote database.
        
        :param email: email address
        :param page:  page number
        :param size:  number of results per page (default: 100, maximum: 10000)
        """
        self.__validate(email=email, page=page, size=size)
        return self._request('email:"%s"' % email.replace('"', ""), page, size)
    
    @apicall
    @cache(300)
    def search_domain(self, domain, page=None, size=None):
        """
        Search for accounts matching the given domain.
        
        :param domain: domain name
        :param page:   page number
        :param size:   number of results per page (default: 100, maximum: 10000)
        """
        self.__validate(domain=domain, page=page, size=size)
        return self._request('domain:"%s"' % domain, page, size)
