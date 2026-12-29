# -*- coding: UTF-8 -*-
import json
import signal
import socket
import sys
from base64 import b64decode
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

    def test_wigle(self):
        def search(r):
            return {'success': False, 'message': "too many queries today"} if "ssid=bad" in r['query'] else \
                   {'success': True, 'totalResults': 1, 'results': [{'ssid': "Net"}], 'searchAfter': "2"}
        with http_server({'GET /api/v2/network/search': search, 'GET /api/v2/network/detail': lambda r:
                          {'success': True, 'results': [{'ssid': "Net"}]} if "0A" in r['query'] else (404, "")}) as (url, reqs):
            api = WiGLEAPI("NAME", "TOKEN", url=url, **FAST)
            self.assertEqual(api.search(ssid="Net", freenet=True, city=None)['searchAfter'], "2")
            self.assertEqual(parse_qs(reqs[-1]['query']), {'ssid': ["Net"], 'freenet': ["true"]})
            self.assertEqual(reqs[-1]['headers']['Authorization'], "Basic TkFNRTpUT0tFTg==")
            api.search("2", ssid="Net")
            self.assertIn("searchAfter=2", reqs[-1]['query'])
            with self.assertRaisesRegex(APIError, "too many queries"):
                api.search(ssid="bad")
            self.assertEqual(api.network("0A:2C:EF:3D:25:1B"), {'ssid': "Net"})
            self.assertEqual(api.network("00:2C:EF:3D:25:1B"), {})
            self.assertRaises(ValueError, api.network, "0A:2C:EF")
            self.assertRaises(ValueError, api.search)
        self.assertRaises(APIError, WiGLEAPI, "NAME")

    def test_zoomeye(self):
        def search(r):
            q = json.loads(r['body'])
            query = b64decode(q['qbase64']).decode()
            data = [{'ip': "1.0.0.1", 'port': 443, 'service': "https", 'product': "nginx", 'country.name': "Belgium"},
                    {'ip': "1.0.0.1", 'port': "22", 'service': "", 'product': None}] if query == 'ip="1.0.0.1"' else []
            return {'code': 60000, 'total': 3 * (len(data) > 0), 'data': data, 'sent': q}
        with http_server({'POST /v2/search': search, 'POST /v2/userinfo': {'code': 60000, 'data': {'username': "me"}},
                          'GET /v2/vuldb/CVE-2020-0001': {'code': 60000, 'data': {'dork': "x"}},
                          'GET /v2/vuldb/CVE-2020-0002': {'code': 50000, 'message': "broken"},
                          'GET /v2/vuldb/CVE-2020-0003': (401, {'message': "bad key", 'details': {'url': "x"}})}) as (url, reqs), in_tmp_dir():
            bot = ZoomEyeBot("KEY", url=url, **FAST)
            with self.assertLogs(bot._logger, "WARNING"):
                self.assertEqual(bot.hosts_from_file(write("1.0.0.0/30")), {'1.0.0.1': {
                    'Ports': "22/unknown, 443/https", 'Software': "nginx", 'Hostnames': "", 'Country': "Belgium"}})
            self.assertEqual(reqs[-1]['headers']['API-KEY'], "KEY")
            sent = bot.search("port=22", facets=["country", "os"], sub_type="v4")['sent']
            self.assertEqual((sent['facets'], sent['sub_type'], "fields" in sent), ("country,os", "v4", False))
            self.assertEqual((bot.account(), bot.vulnerability("cve-2020-0001")), ({'username': "me"}, {'dork': "x"}))
            with self.assertRaisesRegex(APIError, "broken"):
                bot.vulnerability("CVE-2020-0002")
            with self.assertRaisesRegex(APIError, r"bad key \(401\)"):
                bot.vulnerability("CVE-2020-0003")
            self.assertRaises(ValueError, bot.search, "x", sub_type="v5")
            self.assertRaises(ValueError, bot.search, "x", page_size=0)
        self.assertRaises(APIError, ZoomEyeAPI)


class TestReconnaissance(BaseTestCase):
    def test_dnsdb(self):
        saf = lambda *names, end='{"cond": "succeeded"}': "\n".join(['{"cond": "begin"}', "{}"] + [
            json.dumps({'obj': {'rrname': n + ".", 'rrtype': "A", 'rdata': ["1.0.0.1"]}}) for n in names] + ["", end])
        p = "GET /dnsdb/v2/"
        with http_server({p + "rate_limit": {'rate': {'limit': 1000}}, p + "lookup/rrset/name/none.com/ANY": saf(),
                          p + "lookup/rrset/name/*.example.com/ANY": saf("www.example.com", "_WILDCARD_.example.com",
                                                                        "www.example.com"),
                          p + "lookup/rdata/ip/1.0.0.0,24/ANY": saf("a.com", end='{"cond": "limited", "msg": "limit"}'),
                          p + "lookup/rdata/ip/2001%3Adb8%3A%3A1/ANY": saf("b.com"),
                          p + "lookup/rdata/name/ns.com/NS": saf(end='{"cond": "failed", "msg": "timeout"}'),
                          p + "lookup/rdata/name/cut.com/ANY": saf("a.com", end=""),
                          p + "lookup/rdata/name/bad.com/ANY": saf(end='{"cond": "succ'),
                          p + "lookup/rdata/name/quota.com/ANY": (429, "Error: Rate limit exceeded")}) as (url, reqs), \
             in_tmp_dir():
            bot = DNSDBBot("KEY", url=url)
            self.assertEqual(bot.names_from_file(write("example.com"), days=1),
                             {'example.com': ["*.example.com", "www.example.com"]})
            self.assertEqual((reqs[-1]['headers']['X-API-Key'], reqs[-1]['headers']['Accept']), ("KEY", "application/x-ndjson"))
            self.assertEqual(parse_qs(reqs[-1]['query']), {'limit': ["1000"], 'time_last_after': ["-86400"]})
            with self.assertLogs(bot._logger, "WARNING"):
                self.assertEqual(bot.names_from_ips_file(write("1.0.0.0/24\n2001:db8::1")),
                                 {'1.0.0.0/24': ["a.com"], '2001:db8::1': ["b.com"]})
            self.assertEqual((bot.rrset("none.com"), bot.quota()), ([], {'limit': 1000}))
            for args, error in [(("ns.com", "NS"), "timeout"), (("cut.com", ), "truncated"), (("bad.com", ), "truncated"),
                                (("quota.com", ), "429")]:
                with self.subTest(args), self.assertRaisesRegex(APIError, error):
                    bot.rdata.name(*args)
            self.assertRaises(ValueError, bot.rrset, "example.com", "A/x")
            self.assertRaises(ValueError, bot.rrset, "example.com", days=0)
        self.assertRaises(APIError, DNSDBAPI)

    def test_hunter(self):
        def search(r):
            q = {k: v[0] for k, v in parse_qs(r['query']).items()}
            if q['domain'] != "example.com":
                return 400, {'errors': [{'id': "wrong_params", 'code': 400, 'details': "bad domain"}]}
            emails = [{'value': "%d@example.com" % i, 'type': "generic", 'first_name': "A", 'last_name': None,
                       'sources': [{'uri': "http://x"}]} for i in range(120)]
            return {'data': {'emails': emails[int(q['offset']):][:int(q['limit'])]}}
        states = {'ok@a.com': [(202, {}), {'data': {'status': "valid"}}], 'slow@a.com': [(202, {})] * 2, 'odd@a.com': [(222, {})]}
        with http_server({'GET /v2/domain-search': search, 'GET /v2/account': {'data': {'plan_name': "Free"}},
                          'GET /v2/email-count': {'data': {'total': 2}}, 'GET /v2/email-finder': {'data': {'score': 9}},
                          'GET /v2/email-verifier': lambda r: states[parse_qs(r['query'])['email'][0]].pop(0)}) as (url, reqs), \
             in_tmp_dir():
            bot = HunterBot("KEY", url=url, **FAST)
            bot._poll = 0
            with self.assertLogs(bot._logger, "WARNING"):
                found = bot.emails_from_file(write("example.com\nexample.org"), limit=150)
            self.assertEqual((list(found), len(found['example.com'])), (["example.com"], 120))
            self.assertEqual(bot.errors, {'example.org': "bad domain (400)"})
            self.assertEqual(found['example.com'][0], {'Email': "0@example.com", 'Type': "generic", 'Confidence': None,
                                                       'Name': "A", 'Position': "", 'Sources': ["http://x"]})
            self.assertEqual(reqs[0]['headers']['X-API-KEY'], "KEY")
            self.assertEqual(len(bot.emails_from_list("example.com")['example.com']), 10)
            self.assertEqual([bot.account(), bot.count("a.com"), bot.find("a.com", "A", "B")],
                             [{'plan_name': "Free"}, {'total': 2}, {'score': 9}])
            self.assertEqual(bot.verify("ok@a.com"), {'status': "valid"})
            for args, error in [(("slow@a.com", 1), "in progress"), (("odd@a.com", ), "222")]:
                with self.assertRaisesRegex(APIError, error):
                    bot.verify(*args)
            self.assertRaises(ValueError, bot.domain, "a.com", type="x")
            self.assertRaises(ValueError, bot.domain, "a.com", limit=101)
        self.assertRaises(APIError, HunterAPI)

    def test_publicwww(self):
        def search(r):
            q = json.loads(r['body'])
            if q['query'] == "free":
                return 403, {'error': {'code': "plan_required", 'message': "No paid plan"}}
            return {'total': 1, 'truncated': q['page'] == 2, 'index_complete': True, 'results': [{'domain': "a.com"}], 'sent': q}
        with http_server({'POST /v1/search': search, 'GET /v1/account': {'plan': "free"}}) as (url, reqs):
            api = PublicWWWAPI("KEY", url=url, **FAST)
            self.assertEqual(api.search(['"x.js"', "site:be"], snippets=True)['sent'],
                             {'query': ['"x.js"', "site:be"], 'page': 1, 'per_page': 100, 'snippets': True})
            self.assertEqual(reqs[-1]['headers']['Authorization'], "Bearer KEY")
            with self.assertLogs(api._logger, "WARNING"):
                api.search("x", page=2)
            with self.assertRaisesRegex(APIError, r"No paid plan \(403\)"):
                api.search("free")
            self.assertEqual(api.account(), {'plan': "free"})
            self.assertRaises(ValueError, api.search, "")
        self.assertRaises(APIError, PublicWWWAPI)

    def test_securitytrails(self):
        def history(r):
            page = parse_qs(r['query'])['page'][0]
            return {'pages': 2, 'records': [{'first_seen': "2017", 'last_seen': "201" + page, 'organizations': ["Org"],
                                             'values': [{'ip': "1.0.0." + page}]}]}
        d = "/v1/domain/example.com"
        with http_server({'GET %s/subdomains' % d: {'subdomains': ["www", "api"], 'meta': {'limit_reached': True}},
                          'GET ' + d: {'hostname': "example.com"}, 'GET %s/whois' % d: {'registrarName': "R"},
                          'GET %s/associated' % d: {'records': []}, 'GET /v1/history/example.com/dns/a': history,
                          'GET /v1/history/example.com/whois': {'result': {}},
                          'GET /v1/account/usage': {'current_monthly_usage': 1},
                          'POST /v1/domains/list': lambda r: {'sent': json.loads(r['body'])}}) as (url, reqs), in_tmp_dir():
            bot = SecurityTrailsBot("KEY", url=url, **FAST)
            with self.assertLogs(bot._logger, "WARNING"):
                self.assertEqual(bot.names_from_file(write("example.com")), {'example.com': ["api.example.com", "www.example.com"]})
            self.assertEqual(reqs[-1]['headers']['APIKEY'], "KEY")
            self.assertEqual(bot.addresses_from_file(write("example.com")), {'example.com': [
                {'IP': "1.0.0.%d" % i, 'First seen': "2017", 'Last seen': "201%d" % i, 'Organizations': ["Org"]} for i in [1, 2]]})
            self.assertEqual([bot.domain("example.com"), bot.whois("example.com"), bot.associated("example.com"),
                              bot.history.whois("example.com"), bot.usage(), bot.search(ns="ns.com")],
                             [{'hostname': "example.com"}, {'registrarName': "R"}, {'records': []}, {'result': {}},
                              {'current_monthly_usage': 1}, {'sent': {'filter': {'ns': "ns.com"}}}])
            self.assertRaises(ValueError, bot.history.dns, "example.com", "cname")
            self.assertRaises(ValueError, bot.search)
        self.assertRaises(APIError, SecurityTrailsAPI)


class TestThreatIntelligence(BaseTestCase):
    def test_intelx(self):
        pages, ended = {}, []
        def start(r):
            q = json.loads(r['body'])
            pages[q['term']] = [{'status': 3}, {'status': 0, 'records': [{'systemid': "1", 'bucket': "pastes"}, {'systemid': "2"}],
                                                'selectors': [{'selectorvalue': q.get('target')}]}, {'status': 1, 'records': []}]
            if q['term'] == "lost.com":
                pages[q['term']] = [{'status': 2}]
            return {'id': q['term'], 'status': {'bad': 1, 'busy': 2}.get(q['term'], 0), 'softselectorwarning': q['term'] == "soft"}
        def result(r):
            p = pages[parse_qs(r['query'])['id'][0]]
            return p.pop(0) if len(p) > 1 else p[0]
        def end(r):
            ended.append(parse_qs(r['query'])['id'][0])
            return ""
        with http_server({'POST /intelligent/search': start, 'POST /phonebook/search': start, 'GET /phonebook/search/result': result,
                          'GET /intelligent/search/result': result, 'GET /intelligent/search/terminate': end}) as (url, reqs), \
             in_tmp_dir():
            bot = IntelXBot("KEY", url=url, **FAST)
            bot._poll = 0
            self.assertEqual(bot.documents_from_file(write("a.com")), {'a.com': [
                {'Name': "", 'Date': "", 'Bucket': "pastes", 'Link': "https://intelx.io/?did=1"},
                {'Name': "", 'Date': "", 'Bucket': "", 'Link': "https://intelx.io/?did=2"}]})
            self.assertEqual((reqs[0]['headers']['x-key'], reqs[0]['headers']['User-Agent'][:7]), ("KEY", "pybots/"))
            self.assertEqual(ended, [])  # the search was over
            self.assertEqual(len(bot.search("b.com", limit=1)), 1)
            self.assertEqual(bot.phonebook("c.com", "emails", limit=1), [{'selectorvalue': 2}])
            self.assertEqual(ended, ["b.com", "c.com"])
            for term, error in [("bad", "invalid term"), ("busy", "429"), ("soft", "unsupported"), ("lost.com", "not found")]:
                with self.subTest(term), self.assertRaisesRegex(APIError, error):
                    bot.search(term)
            self.assertEqual(ended[2:], ["soft"])
            bot._max_wait = -1
            with self.assertLogs(bot._logger, "WARNING"):
                self.assertEqual(bot.search("slow.com"), [])
            self.assertEqual(ended[3:], ["slow.com"])
            self.assertRaises(ValueError, bot.search, "a.com", date_from="2024-01-01 00:00:00")
            self.assertRaises(ValueError, bot.search, "a.com", limit=0)
            self.assertRaises(ValueError, bot.phonebook, "a.com", "x")
        self.assertRaises(APIError, IntelXAPI)

    def test_pulsedive(self):
        risks = {'1.0.0.1': "high", '1.0.0.2': "none", '1.0.0.3': "retired"}
        def indicator(r):
            i = parse_qs(r['query'])['indicator'][0]
            return {'risk': risks[i], 'riskfactors': [{'description': "found in threat feeds"}], 'threats': [{'name': "Zeus"}],
                    'feeds': [{'name': "F"}], 'stamp_seen': None} if i in risks else (404, {'error': "Indicator not found."})
        with http_server({'GET /api/indicator.php': indicator, 'GET /api/threat.php': {'threat': "Zeus"},
                          'GET /api/explore.php': {'results': [{'indicator': "a.com"}]}}) as (url, reqs), in_tmp_dir():
            bot = PulsediveBot("KEY", url=url, **FAST)
            path = write("1.0.0.1\n1.0.0.2\n1.0.0.3\nnone.com")
            self.assertEqual(bot.risks_from_file(path), {'1.0.0.1': {'Risk': "high", 'Factors': ["found in threat feeds"],
                                                                     'Threats': ["Zeus"], 'Feeds': ["F"], 'Seen': ""}})
            self.assertEqual(list(bot.risks_from_file(path, minimum="none")), ["1.0.0.1", "1.0.0.2"])
            self.assertIn("key=KEY", reqs[-1]['query'])
            api = PulsediveAPI(url=url, **FAST)
            self.assertEqual((api.threat("Zeus"), api.search("risk=high", limit=5)), ({'threat': "Zeus"}, [{'indicator': "a.com"}]))
            self.assertEqual(parse_qs(reqs[-1]['query']), {'q': ["risk=high"], 'type': ["indicators"], 'limit': ["5"]})
            self.assertRaises(ValueError, api.search, "x", type="feeds")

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
