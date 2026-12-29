# -*- coding: UTF-8 -*-
"""Bot dedicated to Pulsedive.

"""
from ._common import *
from ...apis import PulsediveAPI


__all__ = ["PulsediveBot"]

RISKS = ["unknown", "none", "very low", "low", "medium", "high", "critical"]


class PulsediveBot(BulkMixin, PulsediveAPI):
    """
    Class for checking the risk of multiple indicators using Pulsedive.

    :param apikey: API key (optional)
    :param kwargs: JSONBot / API keyword-arguments
    """
    def risks_from_file(self, path, **kwargs):
        """
        Check a list of indicators from a given file.

        :param path: path to the file with the list of IP addresses, domains and URL's
        :return:     dictionary of the indicators that are at risk
        """
        return self.risks_from_list(*read_items(path), **kwargs)

    def risks_from_list(self, *indicators, minimum="low"):
        """
        Check a list of indicators from the given arguments.

        :param indicators: list of IP addresses, domains and URL's
        :param minimum:    lowest risk to be reported (unknown, none, very low, low, medium, high or critical)
        :return:           dictionary of the indicators that are at risk
        """
        level = RISKS.index(minimum)
        def _risk(indicator):
            r = self.indicator(indicator)
            # NB: the indicators that are not active anymore have the risk 'retired'
            if r.get('risk') not in RISKS or RISKS.index(r['risk']) < level:
                return
            return {'Risk': r['risk'], 'Factors': [f['description'] for f in r.get('riskfactors') or []],
                    'Threats': [t['name'] for t in r.get('threats') or []],
                    'Feeds': [f['name'] for f in r.get('feeds') or []], 'Seen': r.get('stamp_seen') or ""}
        return self._bulk(_risk, indicators)
