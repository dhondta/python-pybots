# -*- coding: UTF-8 -*-
"""API client dedicated to SecurityTrails.

"""
from .._common import *
from ....core.utils.api import *



__all__ = ["SecurityTrailsAPI"]


class SecurityTrailsAPI(ServiceMixin, API):
    """
    Class for communicating with the API of SecurityTrails, which collects DNS and WHOIS data and their history.

    Reference: https://docs.securitytrails.com/reference
    Note:      The number of requests per month is limited.

    :param apikey: API key
    :param kwargs: JSONBot / API keyword-arguments
    """
    url = "https://api.securitytrails.com"

    def __init__(self, apikey=None, **kwargs):
        super(SecurityTrailsAPI, self).__init__(apikey, **kwargs)
        self._check_apikey()

    @time_throttle(1)
    def _request(self, reqpath, method="GET", **kwargs):
        """
        Generic request method, adding the API key.
        """
        return self._fetch("/v1" + reqpath, method, aheaders={'APIKEY': self._api_key}, **kwargs)

    @apicall
    @cache(3600)
    def associated(self, domain, page=1):
        """
        Get the domains related to another one.

        :param domain: domain name
        :param page:   page number
        """
        return self._request("/domain/%s/associated" % domain_name(domain), params={'page': page})

    @apicall
    @cache(3600)
    def domain(self, name):
        """
        Get the current DNS records of a host name or a domain.

        :param name: host name or domain name
        """
        return self._request("/domain/" + domain_name(name))

    @apicall
    @cache(3600)
    def history_dns(self, name, rrtype="a", page=1):
        """
        Get the past DNS records of a host name or a domain.

        :param name:   host name or domain name
        :param rrtype: record type (a, aaaa, mx, ns, soa or txt)
        :param page:   page number
        """
        rrtype = rrtype.lower()
        if rrtype not in ["a", "aaaa", "mx", "ns", "soa", "txt"]:
            raise ValueError("Bad record type (should be a, aaaa, mx, ns, soa or txt)")
        return self._request("/history/%s/dns/%s" % (domain_name(name), rrtype), params={'page': page})

    @apicall
    @cache(3600)
    def history_whois(self, domain, page=1):
        """
        Get the past WHOIS records of a domain.

        :param domain: domain name
        :param page:   page number
        """
        return self._request("/history/%s/whois" % domain_name(domain), params={'page': page})

    @apicall
    @cache(3600)
    def search(self, page=1, **filters):
        """
        Search for domains.

        :param page:    page number
        :param filters: filters as documented in the reference, e.g. ipv4="192.0.2.0/24", ns="ns1.example.com" or
                         whois_email="admin@example.com"
        """
        if len(filters) == 0:
            raise ValueError("No filter given")
        return self._request("/domains/list", "POST", params={'page': page}, json={'filter': filters})

    @apicall
    @cache(3600)
    def subdomains(self, domain):
        """
        List the subdomains of a domain.

        :param domain: domain name
        :return:       list of full host names
        """
        domain = domain_name(domain)
        r = self._request("/domain/%s/subdomains" % domain)
        if (r.get('meta') or {}).get('limit_reached'):
            self._logger.warning("Only some of the subdomains are listed for {}".format(domain))
        return ["%s.%s" % (name, domain) for name in r.get('subdomains') or []]

    @apicall
    @cache(300)
    def usage(self):
        """
        Get the number of requests of the current month and its limit.
        """
        return self._request("/account/usage")

    @apicall
    @cache(3600)
    def whois(self, domain):
        """
        Get the current WHOIS record of a domain.

        :param domain: domain name
        """
        return self._request("/domain/%s/whois" % domain_name(domain))
