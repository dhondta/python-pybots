# -*- coding: UTF-8 -*-
"""Bot dedicated to Ransomware.live.

"""
import re

from ._common import *
from ...apis import RansomwareLiveAPI


__all__ = ["RansomwareLiveBot"]


def _is_about(victim, name):
    """
    Check whether a victim is the given organization ; the name has to match whole words of the name or domain of the victim.
    """
    pattern = r"(?<![^\W_])" + re.escape(name.strip()) + r"(?![^\W_])"
    return any(re.search(pattern, victim.get(k) or "", re.I) for k in ["victim", "domain"])


class RansomwareLiveBot(BulkMixin, RansomwareLiveAPI):
    """
    Class for checking whether some organizations are listed as victims by the ransomware groups.

    :param kwargs: JSONBot / API keyword-arguments
    """
    def recent_victims(self, *names):
        """
        Check a list of organizations among the last 100 victims. This only requires a single request, hence this is to be
         preferred for checking regularly.

        :param names: list of names or domains of organizations
        :return:      dictionary of the matching victims by name
        """
        victims = self.recent()
        found = {n: [v for v in victims if _is_about(v, n)] for n in names if n.strip() != ""}
        return {n: v for n, v in found.items() if len(v) > 0}

    def victims_from_file(self, path):
        """
        Search for the organizations from a given file (see victims_from_list).

        :param path: path to the file with the list of names or domains of organizations
        :return:     dictionary of the matching victims by name
        """
        return self.victims_from_list(*read_items(path))

    def victims_from_list(self, *names):
        """
        Search for the organizations from the given arguments among all the victims. This takes one minute per organization,
         because of the rate limit of the service.

        :param names: list of names or domains of organizations
        :return:      dictionary of the matching victims by name
        """
        return self._bulk(lambda n: [v for v in self.search(n) if _is_about(v, n)], [n for n in names if n.strip() != ""])
