# -*- coding: UTF-8 -*-
"""API client dedicated to the Exploit Prediction Scoring System (EPSS).

"""
from .._common import *
from ....core.utils.api import *


__all__ = ["EPSSAPI"]

MAX_ITEMS = 100  # per request


class EPSSAPI(ServiceMixin, API):
    """
    Class for communicating with the API of EPSS, which estimates the probability that a vulnerability is exploited within
     the next 30 days.

    Reference: https://www.first.org/epss/api

    :param kwargs: JSONBot / API keyword-arguments
    """
    url = "https://api.first.org"

    def __init__(self, **kwargs):
        super(EPSSAPI, self).__init__(None, **kwargs)

    @apicall
    @cache(3600)
    def scores(self, *cves):
        """
        Get the scores of vulnerabilities.

        :param cves: CVE identifiers
        :return:     dictionary of the scores by CVE identifier, without those that have no score
        """
        ids, scores = {c: cve_id(c) for c in cves}, {}
        unique = sorted(set(ids.values()))
        for i in range(0, len(unique), MAX_ITEMS):
            for s in self._fetch("/data/v1/epss", params={'cve': ",".join(unique[i:i+MAX_ITEMS])})['data']:
                scores[s['cve']] = {'epss': float(s['epss']), 'percentile': float(s['percentile']), 'date': s['date']}
        return {c: scores[id] for c, id in ids.items() if id in scores}
