# -*- coding: UTF-8 -*-
"""API client dedicated to Censys.

"""
import re
from tinyscript.helpers.data.types import *

from .._common import ip_address, ServiceMixin
from .._common import domain_name as _domain_name
from ....core.utils.api import *


__all__ = ["CensysAPI", "CensysPlatformAPI"]


class CensysAPI(API):
    """
    Class for communicating with the API of Censys.
    
    Reference: https://censys.io/api
    Note:      All API methods are rate-limited to 1 request/second.
    Warning:   This implements the API v1, which Censys has retired ; use CensysPlatformAPI instead.

    :param api_id:     API id
    :param api_secret: API secret
    :param kwargs:     JSONBot / API keyword-arguments
    """
    url = "https://censys.io"
    
    def __init__(self, api_id, api_secret, **kwargs):
        super(CensysAPI, self).__init__((api_id, api_secret), **kwargs)
    
    def __validate(self, index=None, **kwargs):
        """
        Private generic validation function for API arguments.
        """
        reg = {
            'fields': r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$",
            'query':  r"^[0-9a-z]+(\.[0-9a-z]+)*\:\s(.+)$",
            'result': r"^\d{4}(0[0-9]|1[0-2])(0[1-9]|[1-2][0-9]|3[0-1])[A-Z]([0-1][0-9]|2[0-3])[0-5][0-9]$",
            'series': r"^[0-9a-z]+([-_][0-9a-z]+)*$",
        }
        if index not in [None, "ipv4", "websites", "certificates"]:
            raise ValueError("bad index")
        for k, v in kwargs.items():
            if k == "buckets":
                positive_int(v, False)
                if v > 500:
                    raise ValueError("value exceeding maximum allowed (500)")
            elif k == "domain":
                domain_name(v)
            elif k == "fields" and not kwargs.get("no_regex", False):
                for f in (v or []):
                    if f is not None and not re.match(reg[k], f):
                        raise ValueError("bad field value (should be in dot notation)")
            elif k in ["flatten"]:
                if not isinstance(v, bool):
                    raise ValueError("bad boolean flag")
            elif k == "page":
                positive_int(v, False)
            elif k == "query" and not kwargs.get("no_regex", False):
                if not re.match(reg[k], v):
                    raise ValueError("bad query string")
            elif k == "result" and not kwargs.get("no_regex", False):
                if not re.match(reg[k], v):
                    raise ValueError("bad result ID")
            elif k == "series" and not kwargs.get("no_regex", False):
                if not re.match(reg[k], v):
                    raise ValueError("bad series ID")
    
    @time_throttle(1)
    def _request(self, method, reqpath, **kwargs):
        """
        Generic API sending method for appending the API key to the parameters.

        :param method:  HTTP method
        :param reqpath: request path
        :param kwargs:  requests.[...](...) parameters
        """
        kwargs['auth'] = self._api_key
        super(CensysAPI, self)._request("/api/v1" + reqpath, method, **kwargs)
    
    # Create Report endpoint: https://censys.io/api/v1/docs/report
    def _report(self, index, query, field=None, buckets=50, no_regex=False):
        """
        The build report endpoint lets you run aggregate reports on the breakdown of a field in a result set analogous
         to the "Build Report" functionality in the front end. For example, if you wanted to determine the breakdown of
         cipher suites selected by Top Million Websites.
        
        :param query:    query to be executed, e.g. 80.http.get.headers.server: nginx
        :param field:    field to be run a breakdown on in dot notation, e.g. location.country_code
        :param buckets:  maximum number of values to be returned in the report (max is 500)
        :param no_regex: force avoiding regex-based validation
        """
        self.__validate(index, query=query, fields=[field], buckets=buckets, no_regex=no_regex)
        data = {'query': query, 'buckets': buckets}
        if field:
            data['field'] = field
        self._request("post", "/report/%s" % index, json=data)
    
    # Search endpoint: https://censys.io/api/v1/docs/search
    def _search(self, index, query, page=1, fields=None, flatten=True, no_regex=False):
        """
        Searches against the current data in the {0} index and returns a paginated result set of {0} that match the
         search.
        
        :param query:    query to be executed, e.g. 80.http.get.headers.server: nginx
        :param page:     page of the result set to be returned
                          NB:  The number of pages in the result set is available under metadata in any request.
        :param fields:   fields to be returned in the result set in dot notation, e.g. location.country_code
        :param flatten:  format of the returned results
        :param no_regex: force avoiding regex-based validation
        """
        self.__validate(index, query=query, page=page, fields=fields, flatten=flatten, no_regex=no_regex)
        data = {'query': query, 'page': page, 'flatten': flatten}
        if fields:
            data['fields'] = fields
        self._request("post", "/search/%s" % index, json=data)
    
    # View Document endpoint: https://censys.io/api/v1/docs/view
    def _view(self, index, id):
        """
        Returns the current structured data we have on a specific {0}.
        
        :param id: ID of the requested document
        """
        self.__validate(index, id=id)
        self._request("get", "/view/%s/%s" % (index, id))
    
    # Account endpoint: https://censys.io/api/v1/docs/account
    @apicall
    @cache(300)
    def account(self):
        """
        Returns information about your Censys account.
        """
        self._request("get", "/account")
    
    # Get Series endpoint: https://censys.io/api/v1/docs/data
    @apicall
    @cache(300)
    def data(self):
        """
        Returns a data on the types of scans regularly performed ("series").
        """
        self._request("get", "/data")
    
    # View Series endpoint: https://censys.io/api/v1/docs/data
    @apicall
    @cache(300)
    def data_series(self, series, no_regex=False):
        """
        Returns data about a particular series (a scan of the same protocol and destination accross time) including the
         list of scans.
        
        :param series:   ID of the series, e.g., 22-ssh-banner-full_ipv4
        :param no_regex: force avoiding regex-based validation
        """
        self.__validate(series=series, no_regex=no_regex)
        self._request("get", "/data/%s" % series)
    
    # View Result endpoint: https://censys.io/api/v1/docs/data
    @apicall
    @cache(300)
    def data_series_result(self, series, result, no_regex=False):
        """
        Returns data on a particular scan ("result"), as found in the Get Series or View Series endpoints.
        
        :param series: ID of the series, e.g., 22-ssh-banner-full_ipv4
        :param result: ID of the result, e.g., 20150930T0056
        """
        self.__validate(series=series, result=result, no_regex=no_regex)
        self._request("get", "/data/%s/%s" % (series, result))
    
    @apicall
    @cache(300)
    def report_certificates(self, query, field=None, buckets=50, no_regex=False):
        self._report("certificates", query, field, buckets, no_regex)
    report_certificates.__doc__ = _report.__doc__
    
    @apicall
    @cache(300)
    def report_ipv4(self, query, field=None, buckets=50, no_regex=False):
        self._report("ipv4", query, field, buckets, no_regex)
    report_ipv4.__doc__ = _report.__doc__
    
    @apicall
    @cache(300)
    def report_websites(self, query, field=None, buckets=50, no_regex=False):
        self._report("websites", query, field, buckets, no_regex)
    report_websites.__doc__ = _report.__doc__
    
    @apicall
    @cache(300)
    def search_certificates(self, query, page=1, fields=None, flatten=True, no_regex=False):
        self._search("certificates", query, page, fields, flatten, no_regex)
    search_certificates.__doc__ = _search.__doc__.format("certificates")
    
    @apicall
    @cache(300)
    def search_ipv4(self, query, page=1, fields=None, flatten=True, no_regex=False):
        self._search("ipv4", query, page, fields, flatten, no_regex)
    search_ipv4.__doc__ = _search.__doc__.format("ipv4")
    
    @apicall
    @cache(300)
    def search_websites(self, query, page=1, fields=None, flatten=True, no_regex=False):
        self._search("websites", query, page, fields, flatten, no_regex)
    search_websites.__doc__ = _search.__doc__.format("websites")
    
    @apicall
    @cache(300)
    def view_certificate(self, id):
        self._view("certificates", id)
    view_certificate.__doc__ = _view.__doc__.format("certificate")
    
    @apicall
    @cache(300)
    def view_ipv4(self, id):
        self._view("ipv4", id)
    view_ipv4.__doc__ = _view.__doc__.format("ipv4")
    
    @apicall
    @cache(300)
    def view_website(self, id):
        self._view("websites", id)
    view_website.__doc__ = _view.__doc__.format("website")



class CensysPlatformAPI(ServiceMixin, API):
    """
    Class for communicating with the API of the Censys Platform, which replaces the previous ones.

    Reference: https://docs.censys.com/reference/get-started
    Note:      The requests consume credits. The free accounts can only look up hosts, web properties and certificates.

    :param token:           personal access token
    :param organization_id: identifier of the organization whose credits are to be used (default: those of the free account)
    :param kwargs:          JSONBot / API keyword-arguments
    """
    url = "https://api.platform.censys.io"

    def __init__(self, token=None, organization_id=None, **kwargs):
        super(CensysPlatformAPI, self).__init__(token, **kwargs)
        self._check_apikey("missing personal access token")
        self.__params = {'organization_id': organization_id} if organization_id else {}

    @time_throttle(1)
    def _request(self, reqpath, method="GET", **kwargs):
        """
        Generic request method, adding the credentials.
        """
        return self._fetch("/v3/global" + reqpath, method, params=self.__params,
                           aheaders={'Authorization': "Bearer " + self._api_key}, **kwargs)['result']

    @apicall
    @cache(3600)
    def certificate(self, fingerprint):
        """
        Get a certificate.

        :param fingerprint: SHA-256 fingerprint of the certificate
        """
        if not re.match(r"^[0-9a-fA-F]{64}$", fingerprint):
            raise ValueError("Bad SHA-256 fingerprint")
        return self._request("/asset/certificate/" + fingerprint.lower())['resource']

    @apicall
    @cache(3600)
    def host(self, ip):
        """
        Get a host, with its services.

        :param ip: IP address
        """
        return self._request("/asset/host/%s" % ip_address(ip))['resource']

    @apicall
    @cache(3600)
    def hosts(self, *ips):
        """
        Get multiple hosts, using one request per 100 hosts.

        :param ips: IP addresses
        :return:    dictionary of the hosts by IP address, without those that are unknown
        """
        ids, hosts = {ip: str(ip_address(ip)) for ip in ips}, {}
        unique = sorted(set(ids.values()))
        for i in range(0, len(unique), 100):
            for h in self._request("/asset/host", "POST", json={'host_ids': unique[i:i+100]}) or []:
                hosts[str(ip_address(h['resource']['ip']))] = h['resource']
        return {ip: hosts[id] for ip, id in ids.items() if id in hosts}

    @apicall
    @cache(3600)
    def webproperty(self, hostname, port=443):
        """
        Get a web property, that is, what is served for a given host name.

        :param hostname: host name
        :param port:     port number
        """
        return self._request("/asset/webproperty/%s%%3A%d" % (_domain_name(hostname), port))['resource']

    @apicall
    @cache(3600)
    def search(self, query, page_token=None, page_size=100, fields=None):
        """
        Search for hosts, web properties and certificates (not available with a free account).

        :param query:      query, e.g. "host.services: (protocol=SSH and not port: 22)"
        :param page_token: token of the page, as given by 'next_page_token' in the previous results
        :param page_size:  number of results (up to 100)
        :param fields:     list of the only fields to be returned
        """
        data = {'query': query, 'page_size': page_size}
        if page_token:
            data['page_token'] = page_token
        if fields:
            data['fields'] = fields
        return self._request("/search/query", "POST", json=data)
