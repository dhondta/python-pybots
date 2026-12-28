# -*- coding: UTF-8 -*-
"""Bot dedicated to NuclearLeaks.

"""
from ...apis import NuclearLeaksAPI


__all__ = ["NuclearLeaksBot"]


class NuclearLeaksBot(NuclearLeaksAPI):
    """
    Class for requesting information using the NuclearLeaks API.
    
    :param kwargs: JSONBot / API keyword-arguments
    """
    def __check(self, items):
        """
        Get the breaches for each distinct domain of the given emails or domains.
        """
        breaches = {}
        for item in items:
            domain = item.strip().split("@")[-1]
            if domain != "" and domain not in breaches:
                breaches[domain] = self.search(domain)
        return breaches
    
    def breaches_from_file(self, path):
        """
        Check a list of emails or domains from a given file.
        
        :param path: path to the file with the list of emails or domains
        :return:     dictionary of all breaches per domain
        """
        with open(path) as f:
            return self.__check(f)
    
    def breaches_from_list(self, *items):
        """
        Check a list of emails or domains from the given arguments.
        
        :param items: list of emails or domain names
        :return:      dictionary of all breaches per domain
        """
        return self.__check(items)

