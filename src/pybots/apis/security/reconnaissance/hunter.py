# -*- coding: UTF-8 -*-
"""API client dedicated to Hunter.

"""
from time import sleep

from .._common import *
from ....core.utils.api import *



__all__ = ["HunterAPI"]


class HunterAPI(ServiceMixin, API):
    """
    Class for communicating with the API v2 of Hunter, which lists the public professional email addresses.

    Reference: https://hunter.io/api-documentation/v2
    Note:      The searches and verifications consume credits. The free accounts can only get 10 addresses per domain.

    :param apikey: API key
    :param kwargs: JSONBot / API keyword-arguments
    """
    url = "https://api.hunter.io"
    _poll = 5  # seconds, between two requests for the result of a verification

    def __init__(self, apikey=None, **kwargs):
        super(HunterAPI, self).__init__(apikey, **kwargs)
        self._check_apikey()

    @time_throttle(1, requests=5)
    def _request(self, reqpath, **params):
        """
        Generic request method, adding the API key.
        """
        return self._fetch("/v2" + reqpath, params={k: v for k, v in params.items() if v is not None},
                           aheaders={'X-API-KEY': self._api_key})

    @apicall
    @cache(300)
    def account(self):
        """
        Get information about the account, including the remaining credits.
        """
        return self._request("/account")['data']

    @apicall
    @cache(3600)
    def count(self, domain):
        """
        Count the email addresses of a domain.

        :param domain: domain name
        """
        return self._request("/email-count", domain=domain_name(domain))['data']

    @apicall
    @cache(3600)
    def domain(self, domain, type=None, limit=10, offset=0):
        """
        Get the email addresses of a domain, with the pages where these were found.

        :param domain: domain name
        :param type:   only get the addresses of this type (personal or generic)
        :param limit:  maximum number of addresses (up to 100)
        :param offset: number of addresses to be skipped, for getting the next ones
        """
        if type not in [None, "personal", "generic"]:
            raise ValueError("Bad type (should be personal or generic)")
        if not 1 <= limit <= 100:
            raise ValueError("Bad limit (should be between 1 and 100)")
        return self._request("/domain-search", domain=domain_name(domain), type=type, limit=limit, offset=offset)['data']

    @apicall
    @cache(3600)
    def find(self, domain, first_name, last_name):
        """
        Find the most likely email address of a person.

        :param domain:     domain name
        :param first_name: first name of the person
        :param last_name:  last name of the person
        """
        return self._request("/email-finder", domain=domain_name(domain), first_name=first_name, last_name=last_name)['data']

    @apicall
    @cache(3600)
    def verify(self, email, retries=5):
        """
        Check whether an email address can receive messages.

        :param email:   email address
        :param retries: number of times the result is requested again when the verification is still in progress
        """
        for i in range(retries + 1):
            r = self._request("/email-verifier", email=email)
            status = self._response.status_code
            if status == 222:
                raise APIError("the mail server sent an unexpected response", status)
            if status != 202:
                return r['data']
            if i < retries:
                sleep(self._poll)
        raise APIError("verification still in progress", 202)
