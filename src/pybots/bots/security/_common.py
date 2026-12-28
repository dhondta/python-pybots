# -*- coding: UTF-8 -*-
"""Common features of the security bots.

"""
from ipaddress import ip_network

from ...core.utils.api import APIError


__all__ = ["expand", "read_items", "BulkMixin"]

MAX_ADDRESSES = 256


def expand(items, limit=MAX_ADDRESSES):
    """
    List the distinct IP addresses of the given addresses and networks.

    :param items: IP addresses or networks (in CIDR notation)
    :param limit: maximum number of addresses, as each one consumes a request or a credit
    :return:      list of IP addresses
    """
    ips = {}
    for item in items:
        network = ip_network(item.strip(), False)
        if len(ips) + network.num_addresses > limit:
            raise ValueError("Too many IP addresses (more than {})".format(limit))
        ips.update((str(ip), None) for ip in network)
    return list(ips)


def read_items(path):
    """
    Read the items of a file.

    :param path: path to a file with one item per line ; the empty lines and those starting with '#' are ignored
    :return:     list of items
    """
    with open(path) as f:
        return [line.strip() for line in f if line.strip() != "" and not line.strip().startswith("#")]


class BulkMixin(object):
    """
    Mixin for applying an API call to multiple items, continuing when it fails for some of them.
    """
    errors = {}

    def _bulk(self, function, items):
        """
        Apply a function to multiple items.

        :param function: function to be applied to each item
        :param items:    list of items
        :return:         dictionary of the non-empty results by item
        :post:           self.errors populated with the error messages by item
        """
        items, results, self.errors, done = list(dict.fromkeys(items)), {}, {}, 0
        for i, item in enumerate(items):
            try:
                result = function(item)
                done += 1
                if result:
                    results[item] = result
            except APIError as e:
                self._logger.warning("{}: {}".format(item, e))
                self.errors[item] = str(e)
                # bad credentials, not enough credits or too many requests: the next items would fail too
                if e.code in [401, 402, 403, 429]:
                    if done == 0:
                        raise
                    self.errors.update((other, "not checked") for other in items[i+1:])
                    break
                if done == 0 and i == len(items) - 1:
                    raise
        return results
