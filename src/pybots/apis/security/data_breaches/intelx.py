# -*- coding: UTF-8 -*-
"""API client dedicated to Intelligence X.

"""
from time import monotonic, sleep

from .._common import *
from ....__info__ import __version__
from ....core.utils.api import *



__all__ = ["IntelXAPI"]

TARGETS = {'all': 0, 'domains': 1, 'emails': 2, 'urls': 3}


class IntelXAPI(ServiceMixin, API):
    """
    Class for communicating with the API of Intelligence X, which archives leaks, pastes and the darknet.

    Reference: https://github.com/IntelligenceX/SDK
    Note:      The requests are limited to 1 per second and, depending on the license, to a number of credits per day.

    :param apikey: API key, from https://intelx.io/account?tab=developer
    :param kwargs: JSONBot / API keyword-arguments ; set 'url' if this page shows another API URL than the default one
    """
    url = "https://2.intelx.io"
    _max_wait = 60  # seconds, for getting all the results of a search
    _poll = 1       # seconds, between two requests for the results

    def __init__(self, apikey=None, **kwargs):
        super(IntelXAPI, self).__init__(apikey, **kwargs)
        self._check_apikey()

    @time_throttle(1)
    def _request(self, reqpath, method="GET", **kwargs):
        """
        Generic request method, adding the API key and the name of the client, which is required by this service.
        """
        headers = {'x-key': self._api_key, 'User-Agent': "pybots/" + __version__}
        return self._fetch(reqpath, method, aheaders=headers, **kwargs)

    def __search(self, kind, key, term, limit, buckets, **data):
        """
        Start a search, then collect its results until there are no more or there are enough of them.

        :param kind: kind of search (intelligent or phonebook)
        :param key:  name of the list in the results
        """
        if limit < 1:
            raise ValueError("Bad limit (should be at least 1)")
        r = self._request("/%s/search" % kind, "POST", json=dict({
            'term': term, 'buckets': list(buckets or []), 'lookuplevel': 0, 'maxresults': limit, 'timeout': 0,
            'datefrom': "", 'dateto': "", 'sort': 4, 'media': 0, 'terminate': []}, **data))
        if r.get('status') == 1:
            raise APIError("invalid term")
        if r.get('status') == 2:
            raise APIError("too many concurrent searches", 429)
        results, finished, end = [], False, monotonic() + self._max_wait
        try:
            if r.get('softselectorwarning'):
                raise APIError("unsupported term (should be an email address, a domain, a URL, an IP address, ...)")
            while len(results) < limit:
                sleep(self._poll)
                page = self._request("/%s/search/result" % kind, params={'id': r['id'], 'limit': limit - len(results)})
                results.extend(page.get(key) or [])
                if page.get('status') == 2:
                    finished = True
                    raise APIError("search not found")
                if page.get('status') == 1:
                    finished = True
                    break
                if monotonic() > end:
                    self._logger.warning("The search for {} takes too long ; some results are missing".format(term))
                    break
        finally:
            if not finished:  # free the resources of the server, as the concurrent searches are limited
                try:
                    self._request("/intelligent/search/terminate", params={'id': r['id']}, raw=True)
                except APIError as e:
                    self._logger.debug("Search not terminated: {}".format(e))
        return results[:limit]

    @apicall
    @cache(3600)
    def phonebook(self, term, target="all", limit=100):
        """
        List the email addresses, domains and URL's related to a domain.

        :param term:   domain name
        :param target: what to list (all, domains, emails or urls)
        :param limit:  maximum number of results
        :return:       list of dictionaries, notably with the 'selectorvalue'
        """
        if target not in TARGETS:
            raise ValueError("Bad target (should be one of: {})".format(", ".join(TARGETS)))
        return self.__search("phonebook", "selectors", domain_name(term), limit, None, target=TARGETS[target])

    @apicall
    @cache(3600)
    def search(self, term, limit=100, buckets=None, date_from=None, date_to=None):
        """
        Search for the documents that mention something, the newest first.

        :param term:      email address, domain name, URL, IP address, phone number, ... (generic terms are not supported)
        :param limit:     maximum number of results
        :param buckets:   list of the only categories to be searched, e.g. ["pastes", "leaks"]
        :param date_from: start date, e.g. "2024-01-01 00:00:00" (requires date_to)
        :param date_to:   end date (requires date_from)
        """
        if bool(date_from) != bool(date_to):
            raise ValueError("Both dates are required")
        return self.__search("intelligent", "records", term, limit, buckets, datefrom=date_from or "", dateto=date_to or "")
