# -*- coding: UTF-8 -*-
"""Bot dedicated to Intelligence X.

"""
from ._common import *
from ...apis import IntelXAPI


__all__ = ["IntelXBot"]


class IntelXBot(BulkMixin, IntelXAPI):
    """
    Class for searching for multiple terms in the leaks, the pastes and the darknet using Intelligence X.

    :param apikey: API key
    :param kwargs: JSONBot / API keyword-arguments
    """
    def documents_from_file(self, path, **kwargs):
        """
        Search for the documents mentioning the terms from a given file.

        :param path: path to the file with the list of terms
        :return:     dictionary of the documents by term
        """
        return self.documents_from_list(*read_items(path), **kwargs)

    def documents_from_list(self, *terms, limit=100, buckets=None):
        """
        Search for the documents mentioning the terms from the given arguments.

        :param terms:   list of email addresses, domains, URL's, IP addresses, ...
        :param limit:   maximum number of documents per term
        :param buckets: list of the only categories to be searched, e.g. ["pastes", "leaks"]
        :return:        dictionary of the documents by term
        """
        def _documents(term):
            return [{'Name': r.get('name') or "", 'Date': r.get('date') or "", 'Bucket': r.get('bucket') or "",
                     'Link': "https://intelx.io/?did=" + r['systemid']} for r in self.search(term, limit, buckets)]
        return self._bulk(_documents, terms)
