# -*- coding: UTF-8 -*-
"""Bot dedicated to Censys.

"""
from datetime import datetime, timezone

from ._common import *
from ._common import MAX_ADDRESSES
from ...apis import CensysPlatformAPI


__all__ = ["CensysBot"]


def _dn2dict(s):
    """
    This utility function converts a string of type "O=val1, CN=val2, ..." into a dictionary
     {'Organization': "val1", 'CName': "val2", ...}.
    """
    d, k = {}, None
    for p in s.split(", "):
        if "=" in p:
            k, v = p.split("=", 1)
            k = "Organization" if k == "O" else "CName" if k == "CN" else "Country" if k == "C" else k
            d[k] = v
        elif k is not None:  # the value itself contains a comma
            d[k] += ", " + p
    return d


class CensysBot(CensysPlatformAPI):
    """
    Class for requesting multiple information using the API of the Censys Platform.

    :param token:           personal access token
    :param organization_id: identifier of the organization whose credits are to be used
    :param kwargs:          JSONBot / API keyword-arguments
    """
    def hosts_from_certificate(self, *domains, expired=True):
        """
        Enumerate host names for the input domains from the certificates. This relies on the search feature, which is not
         available with a free account ; CertSpotterBot provides a similar feature for free.
        
        :param domains: list of domains
        :param expired: include the expired certificates
        :return:        dictionary of host names found with their certificates
        """
        found, now = {}, datetime.now(timezone.utc)
        for domain in domains:
            domain, token = domain.strip().lower(), None
            while True:
                page = self.search('cert.names: "%s"' % domain, page_token=token)
                for hit in page.get('hits') or []:
                    cert = hit.get('certificate_v1', {}).get('resource')
                    if cert is None:
                        continue
                    parsed = cert.get('parsed') or {}
                    end = (parsed.get('validity_period') or {}).get('not_after')
                    is_expired = end is not None and datetime.fromisoformat(end.replace("Z", "+00:00")) < now
                    if is_expired and not expired:
                        continue
                    names = cert.get('names') or []
                    d = {'Fingerprint': cert['fingerprint_sha256'], 'Issuer': _dn2dict(parsed.get('issuer_dn') or ""),
                         'Names': names, 'Expired': is_expired}
                    for name in names:
                        if name == domain or name.endswith("." + domain):
                            found.setdefault(name, []).append(d)
                token = page.get('next_page_token')
                if not token:
                    break
        return found
    hosts_from_certificates = hosts_from_certificate
    
    def hosts_from_domains_file(self, domains_path, **kwargs):
        """
        Check a list of domain names from a given file.
        
        :param domains_path: path to the file with the list of domain names
        :return:             dictionary of host names found with their certificates
        """
        return self.hosts_from_certificate(*read_items(domains_path), **kwargs)
    
    def hosts_from_ip(self, *ips, limit=MAX_ADDRESSES):
        """
        Check a list of IP addresses from the given arguments.
        
        :param ips:   list of IP addresses or networks (in CIDR notation)
        :param limit: maximum number of addresses, as each one consumes credits
        :return:      dictionary of the hosts that have open ports
        """
        found = {}
        for ip, host in (self.hosts(*expand(ips, limit)) or {}).items():
            services = host.get('services') or []
            if len(services) > 0:
                ports = sorted({(s['port'], (s.get('protocol') or "unknown").lower()) for s in services})
                found[ip] = {'Ports': ", ".join("%d/%s" % p for p in ports),
                             'Country': (host.get('location') or {}).get('country') or ""}
        return found
    hosts_from_ips = hosts_from_ip
    
    def hosts_from_ips_file(self, ips_path, **kwargs):
        """
        Check a list of IP addresses from a given file.
        
        :param ips_path: path to the file with the list of IP addresses or networks (in CIDR notation)
        :return:         dictionary of the hosts that have open ports
        """
        return self.hosts_from_ip(*read_items(ips_path), **kwargs)
