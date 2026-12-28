# -*- coding: UTF-8 -*-
import json
import signal
import socket
import sys
from datetime import datetime, timedelta, timezone
from pybots import *
from pybots.apis.security._common import cve_id, domain_name
from pybots.bots.security._common import expand, read_items
from pybots.core.utils.api import APIError
from types import SimpleNamespace
from urllib.parse import parse_qs

from .utils import *


FAST = {'disable_time_throttling': True}
KEV = "GET /sites/default/files/feeds/known_exploited_vulnerabilities.json"


def write(content, path="list"):
    with open(path, 'w') as f:
        f.write(content)
    return path


class TestCommon(BaseTestCase):
    def test_validation(self):
        self.assertEqual(cve_id(" cve-2021-44228 "), "CVE-2021-44228")
        self.assertEqual([domain_name(d) for d in ["Example.com.", "é.be"]], ["example.com", "xn--9ca.be"])
        for f, bad in [(cve_id, "CVE-1"), (cve_id, "CVE-2021-44228/../x"), (domain_name, "bad"), (domain_name, "a/b.com"),
                       (domain_name, "a..com")]:
            self.assertRaises(ValueError, f, bad)

    def test_items(self):
        self.assertEqual(expand(["10.0.0.0/30", " 10.0.0.1\n", "::1"]), ["10.0.0.%d" % i for i in range(4)] + ["::1"])
        self.assertRaises(ValueError, expand, ["10.0.0.0/8"])
        self.assertRaises(ValueError, expand, ["2001:db8::/32"])
        with in_tmp_dir():
            self.assertEqual(read_items(write("# comment\n a \n\nb")), ["a", "b"])

    def test_errors(self):
        for response, error in [((500, {'detail': "broken"}), r"broken \(500\)"), ((500, "<html>"), r"\(500\)"),
                                ((401, {'error': {'message': "bad token"}}), r"bad token \(401\)"),
                                ((404, "", {'message': "Invalid apiKey."}), r"Invalid apiKey. \(404\)"),
                                ("<html>", "Unexpected response")]:
            with self.subTest(error), http_server({'GET /cve/CVE-2020-0001': response}) as (url, _):
                self.assertRaisesRegex(APIError, error, CVEDBAPI(url=url).cve, "CVE-2020-0001")
        with http_server({}) as (url, _):
            pass
        api = CVEDBAPI(url=url)
        with self.assertLogs(api._logger, "ERROR"), self.assertRaisesRegex(APIError, "No response"):
            api.cve("CVE-2020-0001")

    def test_key_not_sent_to_another_location(self):
        with http_server({'GET /host/1.1.1.1': (302, "", {'Location': "/other"})}) as (url, reqs):
            self.assertRaises(APIError, LeakIXAPI("KEY", url=url).host, "1.1.1.1")
            self.assertEqual([r['path'] for r in reqs], ["/host/1.1.1.1"])

    def test_bulk(self):
        def host(status):
            return status, {'detail': "error"}
        with http_server({'GET /1.0.0.1': {'ports': [1]}, 'GET /1.0.0.2': host(500), 'GET /1.0.0.3': host(404),
                          'GET /1.0.0.4': {'ports': [4]}, 'GET /1.0.0.5': host(429)}) as (url, reqs):
            bot = InternetDBBot(url=url, **FAST)
            ips = ["1.0.0.%d" % i for i in range(1, 7)]
            with self.assertLogs(bot._logger, "WARNING"):
                self.assertEqual(bot.hosts_from_list(*ips), {'1.0.0.1': {'ports': [1]}, '1.0.0.4': {'ports': [4]}})
            self.assertEqual(bot.errors, {'1.0.0.2': "error (500)", '1.0.0.5': "error (429)", '1.0.0.6': "not checked"})
            self.assertEqual(len(reqs), 5)
            with in_tmp_dir():
                self.assertEqual(bot.hosts_from_file(write("1.0.0.1\n1.0.0.3")), {'1.0.0.1': {'ports': [1]}})
            self.assertEqual(bot.errors, {})
            for bad in [("1.0.0.5", "1.0.0.1"), ("1.0.0.2", )]:
                with self.assertLogs(bot._logger, "WARNING"):
                    self.assertRaises(APIError, bot.hosts_from_list, *bad)


class TestExposedDevices(BaseTestCase):
    def test_censys_platform(self):
        def hosts(r):
            return {'result': [{'resource': {'ip': ip}} for ip in json.loads(r['body'])['host_ids'] if ip != "10.0.0.0"]}
        with http_server({'POST /v3/global/asset/host': hosts, 'GET /v3/global/asset/host/1.1.1.1': {'result': {'resource': 1}},
                          'GET /v3/global/asset/certificate/' + 64 * "a": {'result': {'resource': 2}},
                          'GET /v3/global/asset/webproperty/example.com%3A443': {'result': {'resource': 3}},
                          'POST /v3/global/search/query': lambda r: {'result': json.loads(r['body'])}}) as (url, reqs):
            a = CensysPlatformAPI("TOKEN", "ORG", url=url, **FAST)
            self.assertEqual([a.host("1.1.1.1"), a.certificate(64 * "A"), a.webproperty("example.com")], [1, 2, 3])
            self.assertEqual((reqs[-1]['query'], reqs[-1]['headers']['Authorization']), ("organization_id=ORG", "Bearer TOKEN"))
            n = len(reqs)
            self.assertEqual(len(a.hosts(*["10.0.0.%d" % i for i in range(150)])), 149)
            self.assertEqual(len(reqs), n + 2)
            self.assertEqual(a.search("x"), {'query': "x", 'page_size': 100})
            self.assertEqual(a.search("x", "T", 5, ["host.ip"]),
                             {'query': "x", 'page_size': 5, 'page_token': "T", 'fields': ["host.ip"]})
            self.assertRaises(ValueError, a.certificate, "bad")
            self.assertRaises(ValueError, a.host, "bad")
        self.assertRaises(APIError, CensysPlatformAPI)

    def test_censys_bot(self):
        def cert(id, names, **parsed):
            return {'certificate_v1': {'resource': {'fingerprint_sha256': id, 'names': names, 'parsed': parsed}}}
        old, new = {'not_after': "2020-01-01T00:00:00Z"}, {'not_after': "2999-01-01T00:00:00Z"}
        pages = {None: {'next_page_token': "2", 'hits': [cert("1", ["example.com", "other.org"], validity_period=old,
                                                              issuer_dn="C=US, O=Test, Inc., CN=CA"), {'host_v1': {}}]},
                 "2": {'next_page_token': "", 'hits': [cert("2", ["www.example.com", "badexample.com"], validity_period=new)]}}
        hosts = [{'resource': {'ip': "1.0.0.1", 'location': {'country': "Belgium"}, 'services': [
                     {'port': 443, 'protocol': "HTTP"}, {'port': 53}, {'port': 443, 'protocol': "HTTP"}]}},
                 {'resource': {'ip': "1.0.0.2", 'services': None}}]
        with http_server({'POST /v3/global/asset/host': {'result': hosts}, 'POST /v3/global/search/query': lambda r:
                          {'result': pages[json.loads(r['body']).get('page_token')]}}) as (url, _), in_tmp_dir():
            with CensysBot("TOKEN", url=url, **FAST) as bot:
                expected = {'1.0.0.1': {'Ports': "53/unknown, 443/http", 'Country': "Belgium"}}
                self.assertEqual(bot.hosts_from_ips("1.0.0.0/30"), expected)
                self.assertEqual(bot.hosts_from_ips_file(write("1.0.0.1\n\n")), expected)
                self.assertEqual(bot.hosts_from_ip(), {})
                self.assertRaises(ValueError, bot.hosts_from_ip, "1.0.0.0/30", limit=3)
                found = bot.hosts_from_domains_file(write("example.com\n"))
                self.assertEqual({k: [(c['Fingerprint'], c['Expired']) for c in v] for k, v in found.items()},
                                 {'example.com': [("1", True)], 'www.example.com': [("2", False)]})
                self.assertEqual(found['example.com'][0]['Issuer'],
                                 {'Country': "US", 'Organization': "Test, Inc.", 'CName': "CA"})
                self.assertEqual(list(bot.hosts_from_certificates("example.com", expired=False)), ["www.example.com"])

    def test_leakix(self):
        with http_server({'GET /host/1.0.0.1': {'Services': [{'port': "443"}], 'Leaks': None},
                          'GET /host/1.0.0.2': {'Services': None, 'Leaks': None}, 'GET /domain/example.com': {'Leaks': [1]},
                          'GET /api/subdomains/example.com': [{'subdomain': "www.example.com"}]}) as (url, reqs), \
             in_tmp_dir():
            bot = LeakIXBot("KEY", url=url, **FAST)
            expected = {'1.0.0.1': {'services': [{'port': "443"}], 'leaks': []}}
            self.assertEqual(bot.hosts_from_file(write("1.0.0.0/30")), expected)
            self.assertEqual(reqs[-1]['headers']['api-key'], "KEY")
            self.assertEqual(bot.domains_from_file(write("example.com")), {'example.com': {'services': [], 'leaks': [1]}})
            self.assertEqual(bot.subdomains("example.com")[0]['subdomain'], "www.example.com")
            self.assertEqual(bot.subdomains("example.org"), [])
        self.assertRaises(APIError, LeakIXAPI)

    def test_netlas(self):
        host = {'ports': [{'port': 443, 'protocol': "https"}, {'port': 53}], 'organization': "Org", 'ptr': ["a.com"],
                'software': [{'tag': [{'name': "nginx", 'fullname': "Nginx"}, {'name': "php"}]}]}
        with http_server({'GET /api/host/1.0.0.1/': host, 'GET /api/host/example.com/': {'ports': []},
                          'GET /api/responses/': {'items': [{'data': {'ip': "1.0.0.1"}}]}}) as (url, reqs), in_tmp_dir():
            bot = NetlasBot(url=url, **FAST)
            self.assertEqual(bot.hosts_from_file(write("1.0.0.1\nexample.com\n1.0.0.2")), {'1.0.0.1': {
                'Ports': "53/unknown, 443/https", 'Software': "Nginx, php", 'Organization': "Org", 'Hostnames': "a.com"}})
            self.assertNotIn("Authorization", reqs[-1]['headers'])
            self.assertEqual(NetlasAPI("KEY", url=url, **FAST).search("port:22", 20), [{'ip': "1.0.0.1"}])
            self.assertEqual((reqs[-1]['query'], reqs[-1]['headers']['Authorization']), ("q=port%3A22&start=20", "Bearer KEY"))


class TestThreatIntelligence(BaseTestCase):
    def test_abusech(self):
        def threatfox(r):
            q = json.loads(r['body'])
            if q.get('search_term') == "none.com":
                return {'query_status': "no_result", 'data': "Your search did not yield any results"}
            iocs = {'get_iocs': [q.get('days')], 'search_hash': [q.get('hash')]}.get(q['query']) or \
                   [{'ioc': i} for i in ["1.2.3.4:443", "11.2.3.4:80", "http://a.bad.com:80/x", "notbad.com"]]
            return {'query_status': "ok", 'data': iocs}
        def host(r):
            h = parse_qs(r['body'].decode())['host'][0]
            return {'query_status': "invalid_host"} if h == "bad" else {'query_status': "ok", 'urls': [1]} \
                   if h == "1.2.3.4" else {'query_status': "no_results"}
        echo = lambda r: {'query_status': "ok", 'body': r['body'].decode()}
        with http_server({'POST /api/v1/': threatfox, 'POST /v1/host/': host, 'POST /v1/url/': echo,
                          'POST /v1/payload/': echo,
                          'GET /v1/urls/recent/limit/5/': {'query_status': "ok", 'urls': [2]},
                          'GET /v1/urls/recent/limit/1/': {}}) as (url, reqs), in_tmp_dir():
            with AbuseCHBot("KEY", urls={'threatfox': url, 'urlhaus': url}) as bot:
                self.assertEqual(bot.hosts_from_file(write("1.2.3.4\nBAD.com\nnone.com")), {
                    '1.2.3.4': {'urls': [1], 'iocs': [{'ioc': "1.2.3.4:443"}]},
                    'bad.com': {'urls': [], 'iocs': [{'ioc': "http://a.bad.com:80/x"}]}})
                self.assertEqual({r['headers']['Auth-Key'] for r in reqs}, {"KEY"})
                self.assertEqual([bot.threatfox.iocs(7), bot.threatfox.hash("h")], [[7], ["h"]])
                self.assertEqual(bot.urlhaus.lookup.url("http://x/?a=b")['body'], "url=http%3A%2F%2Fx%2F%3Fa%3Db")
                self.assertEqual(bot.urlhaus.lookup.payload(32 * "a")['body'], "md5_hash=" + 32 * "a")
                self.assertEqual(bot.urlhaus.lookup.payload(64 * "a")['body'], "sha256_hash=" + 64 * "a")
                self.assertEqual(bot.urlhaus.recent(5), [2])
                with self.assertRaisesRegex(APIError, "invalid_host"):
                    bot.urlhaus.lookup.host("bad")
                self.assertRaises(APIError, bot.urlhaus.recent, 1)
                for f, arg in [(bot.threatfox.iocs, 8), (bot.urlhaus.lookup.payload, "x"), (bot.urlhaus.recent, 0)]:
                    self.assertRaises(ValueError, f, arg)
        self.assertRaises(APIError, AbuseCHBot)

    def test_certspotter(self):
        now = datetime.now(timezone.utc)
        def cert(id, days, *names, **issuer):
            return {'id': id, 'dns_names': list(names), 'issuer': dict({'name': "CN=CA"}, **issuer), 'revoked': False,
                    'not_before': (now - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    'not_after': "2999-01-01T00:00:00Z"}
        pages = {None: [cert("1", 30, "example.com", "other.org"), cert("2", 20, "*.example.com")],
                 '2': [cert("3", 1, "www.example.com", friendly_name="My CA")]}
        def issuances(r):
            q = parse_qs(r['query'])
            return pages.get(q.get('after', [None])[0], []) if q['domain'] == ["example.com"] else []
        with http_server({'GET /v1/issuances': issuances}) as (url, reqs), in_tmp_dir():
            with CertSpotterBot("KEY", url=url, **FAST) as bot:
                path = write("example.com\nexample.org")
                self.assertEqual(bot.names_from_file(path), {'example.com': ["*.example.com", "example.com", "www.example.com"]})
                self.assertEqual(reqs[0]['headers']['Authorization'], "Bearer KEY")
                self.assertEqual([c['id'] for c in bot.certificates_from_file(path)['example.com']], ["1", "2", "3"])
                new = bot.certificates_from_list("example.com", days=7)['example.com']
                self.assertEqual([(c['id'], c['issuer']) for c in new], [("3", "My CA")])
                self.assertEqual([c['id'] for c in bot.issuances("example.com", after="2")], ["3"])
                with self.assertLogs(bot._logger, "WARNING"):
                    self.assertEqual(len(bot.issuances("example.com", max_pages=1)), 2)

    def test_greynoise(self):
        with http_server({'GET /v3/community/1.0.0.1': {'ip': "1.0.0.1", 'noise': True},
                          'GET /v3/community/1.0.0.2': {'noise': False, 'riot': True}}) as (url, reqs), in_tmp_dir():
            bot = GreyNoiseBot("KEY", url=url)
            self.assertEqual(bot.scanners_from_file(write("1.0.0.0/30")), {'1.0.0.1': {'ip': "1.0.0.1", 'noise': True}})
            self.assertEqual(reqs[0]['headers']['key'], "KEY")
            self.assertEqual(GreyNoiseAPI(url=url).community("1.0.0.3"), {'ip': "1.0.0.3", 'noise': False, 'riot': False})
            self.assertNotIn("key", reqs[-1]['headers'])

    def test_ransomwarelive(self):
        victims = [{'victim': "ACME Corp", 'domain': None}, {'victim': "Acmeville", 'domain': "acmeville.org"},
                   {'victim': "Other", 'domain': "www.example.com"}]
        with http_server({'GET /v2/recentvictims': victims, 'GET /v2/searchvictims/acme': victims[:2],
                          'GET /v2/groups': [{'name': "g"}], 'GET /v2/countryvictims/BE': victims[:1]}) as (url, _), in_tmp_dir():
            bot = RansomwareLiveBot(url=url, **FAST)
            self.assertEqual(bot.recent_victims("acme", "example.com", "none", ""),
                             {'acme': victims[:1], 'example.com': victims[2:]})
            self.assertEqual(bot.victims_from_file(write("acme\nnone")), {'acme': victims[:1]})
            self.assertEqual([bot.groups(), bot.country("be"), bot.country("FR")], [[{'name': "g"}], victims[:1], []])
            self.assertRaises(ValueError, bot.country, "Belgium")


class TestLookalike(BaseTestCase):
    def test_lookalike(self):
        calls, handler, timeout = [], signal.getsignal(signal.SIGINT), socket.getdefaulttimeout()
        def run(**kwargs):
            calls.append(kwargs)
            signal.signal(signal.SIGINT, signal.SIG_IGN)
            d = kwargs['domain']
            return [{'domain': d}, {'domain': "examp1e.com", 'dns_a': ["1.2.3.4"]}] if d == "example.com" else None
        with patch.dict(sys.modules, dnstwist=SimpleNamespace(run=run)), in_tmp_dir():
            with LookalikeBot(threads=4, nameservers=["1.1.1.1", "9.9.9.9"]) as bot:
                self.assertEqual(bot.lookalikes_from_file(write("Example.com\nexample.org"), ["omission", "homoglyph"]),
                                 {'example.com': [{'domain': "examp1e.com", 'dns_a': ["1.2.3.4"]}]})
            self.assertEqual(calls[0], {'domain': "example.com", 'registered': True, 'format': "null", 'threads': 4,
                                        'fuzzers': "omission,homoglyph", 'nameservers': "1.1.1.1,9.9.9.9"})
            self.assertEqual(LookalikeBot().lookalikes_from_list("example.org"), {})
            self.assertNotIn("fuzzers", calls[-1])
        self.assertIs(signal.getsignal(signal.SIGINT), handler)
        self.assertEqual(socket.getdefaulttimeout(), timeout)
        with patch.dict(sys.modules, dnstwist=None), self.assertRaisesRegex(ImportError, r"pybots\[lookalike\]"):
            LookalikeBot()


class TestVulnerabilities(BaseTestCase):
    cves = {'CVE-2020-0001': (.1, 9.8), 'CVE-2020-0002': (.9, 5.0), 'CVE-2020-0003': (.2, 7.0), 'CVE-2020-0004': (.3, 6.0),
            'CVE-2020-0005': (.1, 9.9)}

    def routes(self, **other):
        def entry(cve, ransomware):
            return {'cveID': cve, 'knownRansomwareCampaignUse': ransomware, 'requiredAction': "Patch", 'shortDescription': "KEV",
                    'product': "Log4j"}
        def nvd(r):
            cve = parse_qs(r['query']).get('cveId', [""])[0]
            v = {'id': cve, 'descriptions': [{'lang': "es", 'value': "ES"}, {'lang': "en", 'value': "Summary"}], 'metrics': {
                'cvssMetricV31': [{'type': "Secondary", 'cvssData': {'baseScore': 1.0}}, {'type': "Primary", 'cvssData':
                                  {'baseScore': self.cves.get(cve, (0, 0))[1], 'baseSeverity': "HIGH"}}]}}
            return {'vulnerabilities': [{'cve': v}] if cve in self.cves or cve == "" else []}
        def epss(r):
            return {'data': [{'cve': c, 'epss': str(self.cves[c][0]), 'percentile': "0.5", 'date': "2026-01-01"}
                             for c in parse_qs(r['query'])['cve'][0].split(",") if c in self.cves]}
        return dict({KEV: {'vulnerabilities': [entry("CVE-2020-0003", "Unknown"), entry("CVE-2020-0004", "Known")]},
                     'GET /rest/json/cves/2.0': nvd, 'GET /data/v1/epss': epss}, **other)

    def bot(self, url, *args):
        return VulnBot(*args, urls=dict.fromkeys(["epss", "kev", "nvd", "osv"], url), **FAST)

    def test_apis(self):
        with http_server(self.routes(**{
            'GET /cve/CVE-2020-0001': {'cve_id': "CVE-2020-0001"}, 'GET /cves': lambda r: {'cves': [r['query']]},
            'GET /v1/vulns/GHSA-1': {'id': "GHSA-1"}, 'GET /v1/vulns/x': (404, {'code': 5, 'message': "Vulnerability not found"}),
        })) as (url, reqs):
            nvd, epss, kev = NVDAPI(url=url), EPSSAPI(url=url), KEVAPI(url=url)
            self.assertEqual(nvd.cve("cve-2020-0001")['id'], "CVE-2020-0001")
            self.assertNotIn("apiKey", reqs[-1]['headers'])
            self.assertRaisesRegex(APIError, "CVE-1999-0001 not found", nvd.cve, "CVE-1999-0001")
            self.assertEqual(len(NVDAPI("KEY", url=url).search("log4j", 5, 10)), 1)
            self.assertEqual((reqs[-1]['query'], reqs[-1]['headers']['apiKey']),
                             ("keywordSearch=log4j&resultsPerPage=5&startIndex=10", "KEY"))
            self.assertRaises(ValueError, nvd.search, "x", limit=2001)
            n = len(reqs)
            scores = epss.scores("cve-2020-0002", *["CVE-2019-%04d" % i for i in range(150)])
            self.assertEqual(scores, {'cve-2020-0002': {'epss': .9, 'percentile': .5, 'date': "2026-01-01"}})
            self.assertEqual(len(reqs), n + 2)
            self.assertEqual(len(kev.catalog()), 2)
            self.assertEqual([v['cveID'] for v in kev.search("log4j")], ["CVE-2020-0003", "CVE-2020-0004"])
            self.assertEqual(list(kev.entries("cve-2020-0003", "CVE-2020-0001")), ["cve-2020-0003"])
            self.assertEqual(len(reqs), n + 3)  # the catalog is only requested once
            cvedb, osv = CVEDBAPI(url=url), OSVAPI(url=url)
            self.assertEqual(cvedb.cve("CVE-2020-0001"), {'cve_id': "CVE-2020-0001"})
            self.assertEqual(cvedb.product("nginx", True, 2), ["product=nginx&is_kev=true&sort_by_epss=true&limit=2"])
            self.assertEqual(osv.vulnerability("GHSA-1"), {'id': "GHSA-1"})
            self.assertRaisesRegex(APIError, r"Vulnerability not found \(404\)", osv.vulnerability, "x")

    def test_sort(self):
        with http_server(self.routes()) as (url, reqs), in_tmp_dir():
            with self.bot(url) as bot:
                r = bot.from_file(write("# CVE\nCVE-1999-0001\n" + "\n".join(self.cves) + "\ncve-2020-0001"))
                self.assertEqual([v['cve'][-4:] for v in r], ["0004", "0003", "0002", "0005", "0001", "0001"])
                self.assertEqual(r[0], {'id': "CVE-2020-0004", 'cve': "CVE-2020-0004", 'exploited': True, 'ransomware': True,
                                        'epss': .3, 'cvss': 6.0, 'severity': "HIGH", 'summary': "Summary", 'action': "Patch"})
                self.assertEqual((r[-1]['cve'], r[-1]['epss'], r[-1]['cvss'], bot.errors),
                                 ("CVE-1999-0001", None, None, {}))
                n = len(reqs)
                r = self.bot(url).from_list("CVE-2020-0003", "CVE-2020-0002", details=False)
                self.assertEqual([(v['summary'], v['cvss']) for v in r], [("KEV", None), (None, None)])
                self.assertEqual(len(reqs), n + 2)
                self.assertEqual(bot.from_list(), [])
                self.assertRaises(ValueError, bot.from_list, "bad")

    def test_failures(self):
        down = (503, {'message': "down"})
        with http_server(self.routes(**{'GET /rest/json/cves/2.0': down, KEV: down})) as (url, reqs):
            bot = self.bot(url)
            with self.assertLogs(bot._logger, "WARNING"):
                self.assertEqual([v['cve'][-4:] for v in bot.from_list("CVE-2020-0001", "CVE-2020-0002")], ["0002", "0001"])
            self.assertEqual(bot.errors, {'KEV': "down (503)", 'NVD': "down (503)"})
            self.assertEqual(len([r for r in reqs if r['path'].startswith("/rest")]), 1)
        with http_server({}) as (url, _):
            bot = self.bot(url)
            with self.assertLogs(bot._logger, "WARNING"):
                self.assertRaises(APIError, bot.from_list, "CVE-2020-0001")

    def test_cvss(self):
        old = {'descriptions': [], 'metrics': {'cvssMetricV2': [{'cvssData': {'baseScore': 5.0}, 'baseSeverity': "MEDIUM"}]}}
        for cve, expected in [(old, (5.0, "MEDIUM")), ({'descriptions': []}, (None, None))]:
            with http_server(self.routes(**{'GET /rest/json/cves/2.0': {'vulnerabilities': [{'cve': cve}]}})) as (url, _):
                v = self.bot(url).from_list("CVE-2020-0001")[0]
                self.assertEqual((v['cvss'], v['severity']), expected)

    def test_packages(self):
        def affected(fixed, name="Pkg"):
            return [{'package': {'name': name}, 'ranges': [
                {'type': "ECOSYSTEM", 'events': [{'introduced': "0"}, {'fixed': fixed}]},
                {'type': "GIT", 'events': [{'fixed': "commit"}]}]}]
        pages = {None: {'next_page_token': "2", 'vulns': [
                     {'id': "GHSA-1", 'aliases': ["CVE-2020-0001"], 'summary': "S1", 'database_specific': {'severity': "LOW"},
                      'affected': affected("1.1") + affected("9", "other")},
                     {'id': "PYSEC-1", 'aliases': ["CVE-2020-0001"], 'details': "D", 'affected': affected("1.1")},
                     {'id': "GHSA-0", 'withdrawn': "2020-01-01T00:00:00Z"}]},
                 "2": {'vulns': [{'id': "GHSA-2", 'details': "No CVE"}, {'id': "CVE-2020-0002"}]}}
        def query(r):
            q = json.loads(r['body'])
            if q['package']['name'] == "fail":
                return 400, {'code': 3, 'message': "invalid ecosystem"}
            return pages[q.get('page_token')] if q['package']['name'] == "pkg" and q.get('version') == "1.0" else {}
        with http_server(self.routes(**{'POST /v1/query': query})) as (url, reqs), in_tmp_dir():
            bot = self.bot(url)
            r = bot.from_packages("pkg==1.0", "safe == 2.0", "pkg==1.0")
            self.assertEqual([v['id'] for v in r], ["CVE-2020-0002", "CVE-2020-0001", "GHSA-2"])
            self.assertEqual((r[1]['packages'], r[1]['summary'], r[1]['severity']), ({'pkg==1.0': ["1.1"]}, "S1", "LOW"))
            self.assertEqual((r[2]['cve'], r[2]['summary']), (None, "No CVE"))
            self.assertEqual(len(bot.from_packages("pkg==1.0", details=True)), 3)
            self.assertEqual(bot.from_packages("safe==1.0"), [])
            self.assertEqual(bot.osv.package("safe"), [])
            self.assertNotIn("version", json.loads(reqs[-1]['body']))
            for bad in ["pkg", "pkg==", "==1.0"]:
                self.assertRaises(ValueError, bot.from_packages, bad)
            path = write("# main\npkg[extra]==1.0 ; python_version > '3' # why\nsafe==2.0 \\\n    --hash=sha256:aa\n"
                         "-r other.txt\na>=1.0\nb==1.*\nc===1\n")
            with self.assertLogs(bot._logger, "WARNING") as logs:
                self.assertEqual(len(bot.from_requirements(path)), 3)
            self.assertEqual(len(logs.output), 4)
            with self.assertLogs(bot._logger, "WARNING"):
                self.assertEqual(len(bot.from_packages("pkg==1.0", "fail==1")), 3)
            self.assertEqual(bot.errors, {'fail==1': "invalid ecosystem (400)"})
            with self.assertLogs(bot._logger, "WARNING"):
                self.assertRaises(APIError, bot.from_packages, "fail==1", ecosystem="bad")
