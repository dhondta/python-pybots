# -*- coding: UTF-8 -*-
"""API client dedicated to DNSDB.

"""
import json
import re
from ipaddress import ip_network

from .._common import *
from ....core.utils.api import *



__all__ = ["DNSDBAPI"]


class DNSDBAPI(ServiceMixin, API):
    """
    Class for communicating with the API v2 of DNSDB (Farsight, now DomainTools), the history of the DNS records.

    Reference: https://docs.domaintools.com/api/dnsdb/
    Note:      The number of requests is limited by the quota of the API key.

    :param apikey: API key
    :param kwargs: JSONBot / API keyword-arguments
    """
    url = "https://api.dnsdb.info"

    def __init__(self, apikey=None, **kwargs):
        super(DNSDBAPI, self).__init__(apikey, **kwargs)
        self._check_apikey()

    def _request(self, reqpath, **kwargs):
        """
        Generic request method, adding the API key.
        """
        return self._fetch("/dnsdb/v2" + reqpath, aheaders={'X-API-Key': self._api_key, 'Accept': "application/x-ndjson"},
                           **kwargs)

    def __lookup(self, reqpath, rrtype, limit, days):
        """
        Get the records from a stream of JSON objects, one per line, whose last one tells whether the query succeeded.
        """
        if not re.match(r"^[A-Za-z0-9-]+$", rrtype):
            raise ValueError("Bad record type '{}'".format(rrtype))
        params = {'limit': limit}
        if days is not None:
            if days <= 0:
                raise ValueError("Bad number of days (should be positive)")
            params['time_last_after'] = -int(days * 86400)
        r = self._request("/lookup/%s/%s" % (reqpath, rrtype), params=params, raw=True)
        records, condition, message = [], None, None
        try:
            for line in r.content.decode().splitlines():
                if line.strip() == "":
                    continue
                item = json.loads(line)
                condition, message = item.get('cond', "ongoing"), item.get('msg')
                if 'obj' in item:
                    records.append(item['obj'])
        except ValueError:
            condition = None
        if condition == "limited":
            self._logger.warning("Only the first {} records are listed ({})".format(len(records), message))
        elif condition == "failed":
            raise APIError(message or "query failed")
        elif condition != "succeeded":
            raise APIError("truncated response")
        return records

    @apicall
    @cache(60)
    def quota(self):
        """
        Get the quota of the API key (this does not consume it).
        """
        return self._request("/rate_limit")['rate']

    @apicall
    @cache(3600)
    def rdata_ip(self, ip, limit=1000, days=None):
        """
        List the names that point, or have pointed, to an IP address.

        :param ip:    IP address or network (in CIDR notation)
        :param limit: maximum number of records
        :param days:  only list the records seen within this number of days
        """
        net = ip_network(ip.strip() if isinstance(ip, str) else ip, False)
        value = str(net.network_address)
        if net.num_addresses > 1:
            value += ",%d" % net.prefixlen  # a comma, as a slash would be a separator of the path
        return self.__lookup("rdata/ip/" + value.replace(":", "%3A"), "ANY", limit, days)

    @apicall
    @cache(3600)
    def rdata_name(self, name, rrtype="ANY", limit=1000, days=None):
        """
        List the records that point, or have pointed, to a name, e.g. the domains using a name server.

        :param name:   domain name
        :param rrtype: record type, e.g. "NS"
        :param limit:  maximum number of records
        :param days:   only list the records seen within this number of days
        """
        return self.__lookup("rdata/name/" + domain_name(name), rrtype, limit, days)

    @apicall
    @cache(3600)
    def rrset(self, name, rrtype="ANY", limit=1000, days=None):
        """
        List the current and past records of a name.

        :param name:   domain name, starting with "*." for including the subdomains
        :param rrtype: record type, e.g. "A"
        :param limit:  maximum number of records
        :param days:   only list the records seen within this number of days
        """
        wildcard = name.strip().startswith("*.")
        name = domain_name(name.strip()[2 if wildcard else 0:])
        return self.__lookup("rrset/name/" + ("*." if wildcard else "") + name, rrtype, limit, days)
