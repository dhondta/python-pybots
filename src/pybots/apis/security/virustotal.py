# -*- coding: UTF-8 -*-
"""API client dedicated to VirusTotal API.

"""
import os
from tinyscript.helpers.data.types import *

from ...core.utils.api import *


__all__ = ["VirusTotalAPI"]

URL = "https://www.virustotal.com"


def valid_hash(f):
    if not (is_md5(f) or is_sha1(f) or is_sha256(f)):
        raise ValueError("not a valid resource hash")


class VirusTotalAPI(API):
    """
    Class for communicating with the API v2 of VirusTotal.
    
    Reference: https://docs.virustotal.com/v2.0/reference
    Note:      The public API is rate-limited to 4 requests/minute.

    :param api_key: API key
    :param public:  whether the usage of the API is public
    :param kwargs:  JSONBot / API keyword-arguments
    """
    resource_types = {
        'file': ["behaviour", "download", "network-traffic", "report", "rescan", "scan"],
        'url': ["feed", "report", "scan"],
        'domain': ["report"],
        'ip-address': ["report"],
        'comments': ["get", "put"],
    }
    
    def __init__(self, api_key, public=True, **kwargs):
        # NB: no 'url' class attribute as this name holds the calls related to URL's, i.e. .url.report(...)
        kwargs.setdefault('url', URL)
        super(VirusTotalAPI, self).__init__(api_key, **kwargs)
        self.public = public
        self._disable_time_throttling |= not public
    
    def __validate(self, restype, action):
        """
        Private validation function for the resource type and its action.
        """
        if restype not in self.resource_types.keys():
            raise ValueError("bad resource type")
        if action not in self.resource_types[restype]:
            raise ValueError("bad action (given the resource type)")

    @time_throttle(60, requests=4)
    def _request(self, method, restype, action, extra=None, **kwargs):
        """
        Generic API sending method for appending the API key to the parameters.

        :param method:  HTTP method
        :param restype: resource type (file, url, domain, ip-address, comments)
        :param action:  action item to be processed for the given resource
        :param extra:   additional URL subpath to be used
        """
        self.__validate(restype, action)
        reqpath = "/vtapi/v2/%s/%s" % (restype, action)
        if extra:
            reqpath += "/%s" % extra
        reqpath = kwargs.pop('override_url', None) or reqpath
        kwargs['params'] = dict(kwargs.get('params') or {}, apikey=self._api_key)
        # the JSON bot sets its content type for the whole session while VirusTotal expects forms
        kwargs['aheaders'] = {'Content-Type': None}
        super(VirusTotalAPI, self)._request(reqpath, method, **kwargs)
        code = getattr(self._response, "status_code", None)
        if code in [204, 400, 403]:
            raise APIError({204: "request rate limit exceeded", 400: "bad request", 403: "forbidden"}[code], code)

    def __download(self, action, hash):
        """
        Get the raw content of a file resource.
        """
        valid_hash(hash)
        self._request("get", "file", action, params={'hash': hash})
        if self._response is None or self._response.status_code != 200:
            raise APIError("could not download the resource", getattr(self._response, "status_code", None))
        return self._response.content

    # ------------------------------- COMMENTS ---------------------------------
    @apicall
    @cache(300)
    def comments_get(self, resource, before=None):
        """
        Get comments for a file or URL.
        
        :param resource: either a md5/sha1/sha256 hash of the file or the URL
        :param before:   datetime token for iterating over comments when the resource has been commented on more than 25
                          times
        """
        params = {'resource': resource}
        if before:
            params['before'] = before
        self._request("get", "comments", "get", params=params)

    @apicall
    @invalidate("comments_get")
    def comments_put(self, resource, comment):
        """
        Post a comment on a file or URL.
        
        :param resource: either a md5/sha1/sha256 hash of the file or the URL
        :param comment:  text of the comment
        """
        self._request("post", "comments", "put", data={'resource': resource, 'comment': comment})

    # -------------------------------- DOMAINS ---------------------------------
    @apicall
    @cache(300)
    def domain_report(self, domain):
        """
        Retrieve a domain report.
        
        :param domain: domain name
        """
        domain_name(domain)
        self._request("get", "domain", "report", params={'domain': domain})
    
    # --------------------------------- FILES ----------------------------------
    @apicall
    @private
    @cache(300)
    def file_behaviour(self, hash):
        """
        Retrieve behaviour report.
        
        :param hash: file's hash (md5/sha1/sha256)
        """
        valid_hash(hash)
        self._request("get", "file", "behaviour", params={'hash': hash})
    
    @apicall
    @private
    def file_download(self, hash):
        """
        Download a file.
        
        :param hash: file's hash (md5/sha1/sha256)
        :return:     content of the file
        """
        return self.__download("download", hash)
    
    @apicall
    @private
    def file_traffic(self, hash):
        """
        Retrieve the network traffic dump.
        
        :param hash: file's hash (md5/sha1/sha256) whose network traffic dump is to be retrieved
        :return:     content of the PCAP file
        """
        return self.__download("network-traffic", hash)

    @apicall
    @cache(300)
    def file_report(self, resource, allinfo=False):
        """
        Retrieve file scan reports.
        
        :param resource: resource's identifier (md5/sha1/sha256 hash or scan ID)
        :param allinfo:  return additional information about the file (private API only)
        """
        params = {'resource': resource}
        if allinfo:
            params['allinfo'] = "true"
        self._request("get", "file", "report", params=params)

    @apicall
    @invalidate("file_report")
    def file_rescan(self, resource):
        """
        Rescan an already submitted file.
        
        :param resource: file's hash (md5/sha1/sha256)
        """
        valid_hash(resource)
        self._request("post", "file", "rescan", params={'resource': resource})

    @apicall
    @invalidate("file_report")
    def file_scan(self, filename):
        """
        Upload and scan a file.
        
        :param filename: local file to be scanned
        """
        size, kwargs = os.stat(filename).st_size, {}
        if size > (32 if self.public else 200) * 1024 * 1024:
            raise APIError("File is too big")
        if size > 32 * 1024 * 1024:
            # files larger than 32MB must be sent to a dedicated URL
            self._request("get", "file", "scan", "upload_url")
            kwargs['override_url'] = self._json['upload_url']
        with open(filename, 'rb') as f:
            self._request("post", "file", "scan", files={'file': (os.path.basename(filename), f)}, **kwargs)

    # ---------------------------------- IPS -----------------------------------
    @apicall
    @cache(300)
    def ip_report(self, ip):
        """
        Retrieve an IP address report.
        
        :param ip: a valid IPv4 address in dotted quad notation
        """
        ipv4_address(ip)
        self._request("get", "ip-address", "report", params={'ip': ip})

    # --------------------------------- URLS -----------------------------------
    @apicall
    @private
    def url_feed(self, package):
        """
        Retrieve live feed of all URLs submitted to VirusTotal.
        
        :param package: time window to pull reports on all items received during such window (format: YYYYMMDDThhmm)
        :return:        content of the package (bzip2-compressed, with one JSON report per line)
        """
        self._request("get", "url", "feed", params={'package': package})
        if self._response is None or self._response.status_code != 200:
            raise APIError("could not retrieve the feed", getattr(self._response, "status_code", None))
        return self._response.content
    
    @apicall
    @cache(300)
    def url_report(self, resource, allinfo=False, scan=False):
        """
        Retrieve URL scan reports.
        
        :param resource: scanned URL or scan ID
        :param allinfo:  return additional information about the URL (private API only)
        :param scan:     automatically submit the URL for analysis if no report is found
        """
        params = {'resource': resource}
        if allinfo:
            params['allinfo'] = "true"
        if scan:
            params['scan'] = 1
        self._request("get", "url", "report", params=params)

    @apicall
    @invalidate("url_report")
    def url_scan(self, url):
        """
        Scan an URL.
        
        :param url: URL that should be scanned
        """
        self._request("post", "url", "scan", data={'url': url})
