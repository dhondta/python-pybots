# -*- coding: UTF-8 -*-
"""Bot dedicated to Hunter.

"""
from ._common import *
from ...apis import HunterAPI


__all__ = ["HunterBot"]


class HunterBot(BulkMixin, HunterAPI):
    """
    Class for listing the public email addresses of multiple domains using Hunter.

    :param apikey: API key
    :param kwargs: JSONBot / API keyword-arguments
    """
    def emails_from_file(self, path, **kwargs):
        """
        List the email addresses of the domains from a given file.

        :param path: path to the file with the list of domains
        :return:     dictionary of the email addresses by domain
        """
        return self.emails_from_list(*read_items(path), **kwargs)

    def emails_from_list(self, *domains, limit=10):
        """
        List the email addresses of the domains from the given arguments.

        :param domains: list of domains
        :param limit:   maximum number of addresses per domain (the free accounts are limited to 10)
        :return:        dictionary of the email addresses by domain
        """
        def _emails(domain):
            emails = []
            while len(emails) < limit:
                size = min(100, limit - len(emails))
                page = self.domain(domain, limit=size, offset=len(emails))['emails']
                emails.extend(page)
                if len(page) < size:
                    break
            return [{'Email': e['value'], 'Type': e.get('type') or "", 'Confidence': e.get('confidence'),
                     'Name': " ".join(n for n in [e.get('first_name'), e.get('last_name')] if n),
                     'Position': e.get('position') or "", 'Sources': [s['uri'] for s in e.get('sources') or []]}
                    for e in emails]
        return self._bulk(_emails, domains)
