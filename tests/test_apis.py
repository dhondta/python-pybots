# -*- coding: UTF-8 -*-
import hashlib
import json
import sys
from operator import attrgetter
from pybots import *
from pybots.bots.security.censys import _getall
from pybots.core.utils.api import API, APIError, NoResultError
from urllib.parse import parse_qs

from .utils import *


ID = "1VxiaJb93Gn8TUnM"


class TestDataBreaches(BaseTestCase):
    def test_dehashed(self):
        def search(r):
            if r['headers']['Dehashed-Api-Key'] != "KEY":
                return 401, {'error': "bad key"}
            return {'balance': 9, 'entries': [json.loads(r['body'])]}
        with http_server({'POST /v2/search': search}) as (url, _):
            a = DeHashedAPI("a@example.com", "KEY", url=url)
            self.assertEqual(a.search("name:x", 2), [{'query': "name:x", 'page': 2, 'size': 100}])
            self.assertEqual(a.balance, 9)
            self.assertEqual(a.search.account("b@example.com")[0]['query'], 'email:"b@example.com"')
            self.assertEqual(a.search.domain("example.com", size=5)[0], {'query': 'domain:"example.com"', 'page': 1,
                                                                         'size': 5})
            self.assertRaises(ValueError, a.search, "x", size=10001)
            with self.assertRaisesRegex(APIError, r"bad key \(401\)"):
                DeHashedAPI(api_key="BAD", url=url).search("x")
        self.assertRaises(APIError, DeHashedAPI)

    def test_haveibeenpwned(self):
        breach, limit = [{'Name': "Test"}], [(429, {'statusCode': 429, 'message': "Slow down"})]
        with http_server({
            'GET /api/v3/breaches': lambda r: breach if "domain=" not in r['query'] or "example.com" in r['query'] else [],
            'GET /api/v3/breach/Test': breach[0], 'GET /api/v3/dataclasses': lambda r: limit.pop() if limit else ["a"],
            'GET /api/v3/breachedaccount/a@example.com': lambda r: breach if r['headers']['hibp-api-key'] == "KEY" else [],
        }) as (url, reqs):
            a = HaveIBeenPwnedAPI(app="test", url=url)
            self.assertEqual([a.breaches(), a.breaches("example.com"), a.breaches("example.org")], [breach, breach, []])
            self.assertEqual(reqs[-1]['headers']['User-Agent'], "test")
            self.assertEqual(a.breach("Test"), breach[0])
            self.assertRaises(APIError, a.breach, "Unknown")
            with patch("time.sleep"):
                self.assertEqual(a.dataclasses(), ["a"])
            self.assertRaises(APIError, a.breachedaccount, "a@example.com")
            a = HaveIBeenPwnedAPI("KEY", url=url)
            self.assertEqual(a.breachedaccount("a@example.com", domain="example.com"), breach)
            self.assertEqual(a.breachedaccount("b@example.com"), [])
            self.assertEqual(a.pasteaccount("b@example.com"), [])
            with HaveIBeenPwnedBot(url=url) as bot, in_tmp_dir():
                expected = {'example.com': breach, 'example.org': []}
                self.assertEqual(bot.breaches_from_list("a@example.com", "example.org", "example.com"), expected)
                with open("list", 'w') as f:
                    f.write("a@example.com\n\nexample.org\n")
                self.assertEqual(bot.breaches_from_file("list"), expected)
                self.assertEqual(bot.breaches_from_list(), {})

    def test_pwned_passwords(self):
        h = hashlib.sha1(b" pass ").hexdigest().upper()
        with http_server({'GET /range/' + h[:5]: "0" * 35 + ":1\r\n" + h[5:] + ":42\r\n"}) as (url, _), in_tmp_dir():
            with PwnedPasswordsBot(url=url) as bot:
                self.assertEqual(bot.counts(" pass "), {' pass ': 42})
                self.assertEqual(bot.check_from_list(" pass "), [" pass "])
                with open("list", 'w') as f:
                    f.write(" pass \n\n")
                self.assertEqual(bot.check_from_file("list"), [" pass "])
                self.assertRaises(APIError, bot.count, "other")
                with patch("hashlib.sha1") as sha1:  # same prefix but not in the results
                    sha1.return_value.hexdigest.return_value = h[:5] + "F" * 35
                    self.assertEqual(bot.count("x"), 0)
                    self.assertEqual(bot.check_from_list("x"), [])
                    with open("list", 'w') as f:
                        f.write("x\n")
                    self.assertEqual(bot.check_from_file("list"), [])

    def test_nuclearleaks(self):
        page = '<table id="breaches-table"><thead><tr><th>Database</th><th>Entries</th><th>Dump Date</th></tr></thead>' \
               '<tbody><tr><td>example.com</td><td>1,234</td><td>2016-01</td></tr></tbody></table>'
        with http_server({'GET /': page}) as (url, _), in_tmp_dir():
            row = {'database': "example.com", 'entries': 1234, 'dump_date': "2016-01", 'year': 2016}
            with NuclearLeaksBot(url=url) as bot:
                self.assertEqual(bot.breaches_from_list("a@example.com", "example.org"), {'example.com': [row],
                                                                                         'example.org': []})
                with open("list", 'w') as f:
                    f.write("a@example.com\n\nb@example.com\n")
                self.assertEqual(bot.breaches_from_file("list"), {'example.com': [row]})

    def test_unavailable_services(self):
        self.assertRaises(NotImplementedError, GhostProjectAPI)
        self.assertRaises(NotImplementedError, HaveIBeenSoldBot)


class TestDefaultCredentials(BaseTestCase):
    def test_cirtnet(self):
        vendors = '<a class="vendor-link" href="?vendor=A%20B">A B</a><a class="vendor-link" href="?vendor=C">C</a>'
        table = '<div class="cirt-dp-vendor"><table>%s</table></div>' % "<tr><td></td></tr>".join(
            "<tr><th>Product</th><td>P%d</td></tr><tr><th>User</th><td>(none)</td></tr><tr><th>Pass</th><td>admin</td></tr>"
            % i for i in (1, 2))
        with http_server({'GET /passwords/': lambda r: {'': vendors, 'vendor=A%20B': table}.get(r['query'], "none")}) as \
             (url, _):
            a = CIRTnetAPI(url=url)
            rows = [{'name': "P%d" % i, 'user': "", 'password': "admin"} for i in (1, 2)]
            self.assertEqual(a.vendors, ["A B", "C"])
            self.assertEqual(a.credentials("A B"), {'data': rows})
            self.assertEqual(a.search("p2"), [dict(rows[1], vendor="A B")])
            self.assertEqual(a.search("admin", vendor="A B"), [dict(r, vendor="A B") for r in rows])
            self.assertRaises(APIError, a.search, "x", vendor="C")

    def test_datarecovery(self):
        cells = lambda t, l: "<tr>%s</tr>" % "".join("<{0}><span>{1}</span></{0}>".format(t, x) for x in l)
        page = '<div class="table-responsive"><table><tbody>%s</tbody></table></div>' % (
            cells("th", ["Manufacturer", "Model/Name", "User"]) + cells("td", ["3Com", "\u2013", "root"]))
        with http_server({'GET /rd/default-passwords': page}) as (url, _):
            a = DataRecoveryAPI(url=url)
            self.assertEqual(a.vendors, ["3Com"])
            self.assertEqual(a.credentials("3com"), {'data': [{'name': "", 'user': "root"}]})
            self.assertEqual(a.search("ROOT"), [{'vendor': "3Com", 'name': "", 'user': "root"}])

    def test_passwordsdatabase(self):
        home = '<table><tr><td>Vendors<table><tr><td>Vendors<a>A&amp;B</a></td></tr></table></td></tr></table>'
        page = '<table><tr><td><h1>Defaut Password List</h1></td></tr><tr><td><h2>1 - A&amp;B X1 default password</h2></td>' \
               '</tr><tr><td><p><span>Method:</span>: HTTP, Telnet</p><p><span>Password:</span>: admin</p></td></tr></table>'
        with http_server({'GET /': home, 'GET /vendor/a_amp;b': page}) as (url, _):
            a = PasswordsDatabaseAPI(url=url)
            self.assertEqual(a.vendors, ["A&B"])
            with patch.object(API, "_sanitize", staticmethod(lambda k, v: (k.strip(": ").lower(), v.strip(": ")))):
                row = a.credentials("A&B")['data'][0]
            self.assertEqual(row, {'name': "X1", 'method': ["http", "telnet"], 'password': "admin"})
            self.assertEqual(a.search("telnet"), [dict(row, vendor="A&B")])
            self.assertRaises(APIError, a.credentials, "FILE c:")

    def test_routerpasswords(self):
        val = '<span class="rp-val%s"><span class="rp-val__text">%s</span><button>Copy</button></span>'
        page = '<table class="rp-table"><thead><tr><th>Model</th><th>Protocol</th><th>Username</th><th>Password</th></tr>' \
               '</thead><tbody><tr><td>X1</td><td>HTTP</td><td>%s</td><td>%s</td></tr></tbody></table>'
        home = '<script type="application/json">{"other": 1}</script><script type="application/json">' \
               '[{"n":"A B","u":"https://www.routerpasswords.com/router-password/a-b/","c":1}]</script>'
        with http_server({'GET /': home, 'GET /router-password/a-b/': page % (val % ("", "root"),
                          val % (" rp-val--empty", "no password set"))}) as (url, _):
            a = RouterPasswordsAPI(url=url)
            row = {'name': "X1", 'protocol': ["http"], 'username': "root", 'password': ""}
            self.assertEqual(a.vendors, ["A B"])
            self.assertEqual(a.credentials("a b"), {'data': [row]})
            self.assertEqual(a.search("root"), [dict(row, vendor="A B")])
            self.assertRaises(APIError, a.credentials, "unknown")

    def test_saynamweb(self):
        row = lambda *l: "<tr>%s</tr>" % "".join("<td>%s</td>" % x for x in l)
        page = '<div role="main"><table><tr><td><table><tbody>%s</tbody></table></td></tr></table></div>' % (
            row("Vendor", "Access Type", "Password") + row("A", "Multi", "(any 3 characters)"))
        with http_server({'GET /site/saynamweb/password': page}) as (url, _):
            a = SaynamWebAPI(url=url)
            self.assertEqual(a.credentials("a"), {'data': [{'access-type': [], 'password': "***"}]})
            self.assertEqual((a.vendors, len(a.search("a"))), (["A"], 1))
        with http_server({'GET /site/saynamweb/password': "sign in"}) as (url, _):
            self.assertRaises(APIError, SaynamWebAPI, url=url)


class TestExposedDevices(BaseTestCase):
    def test_censys(self):
        def certificates(r):
            q = json.loads(r['body'])
            d = {'parsed.subject_dn': "C=US, O=Test, Inc., CN=%d.example.com" % q['page'], 'parsed.names': [], 'tags': [],
                 'parsed.issuer_dn': "CN=CA", 'parsed.fingerprint_sha256': str(q['page'])}
            return {'status': "ok", 'metadata': {'count': 2, 'pages': 2, 'page': q['page']}, 'results': [d]}
        ip = {'status': "ok", 'metadata': {'count': 1, 'pages': 1}, 'results': [{'ip': "1.2.3.4", 'protocols': ["80/http"]}]}
        with http_server({'POST /api/v1/search/certificates': certificates, 'POST /api/v1/search/ipv4': ip,
                          'POST /api/v1/report/ipv4': lambda r: json.loads(r['body']), 'GET /api/v1/data/s/20150930T0056':
                          {'id': 1}, 'GET /api/v1/view/ipv4/1.2.3.4': {'ip': 1}}) as (url, _), in_tmp_dir():
            with CensysBot("ID", "SECRET", url=url, disable_time_throttling=True) as bot:
                for _ in range(2):  # the second time, from the cache
                    r = bot.hosts_from_certificate("example.com")
                    self.assertEqual({k: len(v) for k, v in r.items()}, {'1.example.com': 1, '2.example.com': 1})
                hosts = {'1.2.3.4': {'Ports': "80/http", 'Country': ""}}
                self.assertEqual(bot.hosts_from_ip("1.2.3.4"), hosts)
                with open("list", 'w') as f:
                    f.write("1.2.3.4\n\n")
                self.assertEqual(bot.hosts_from_ips_file("list"), hosts)
                self.assertEqual(bot.report.ipv4("ip: x", "ip", 10), {'query': "ip: x", 'buckets': 10, 'field': "ip"})
                self.assertEqual(bot.report.ipv4("ip: x"), {'query': "ip: x", 'buckets': 50})
                self.assertEqual(bot.data.series.result("s", "20150930T0056"), {'id': 1})
                self.assertEqual(bot.view.ipv4("1.2.3.4"), {'ip': 1})
                self.assertRaises(ValueError, bot.data.series, "bad series")

    def test_shodan(self):
        host = {'ip_str': "1.2.3.4", 'transport': "tcp", 'port': 80, 'location': {'country_code': "BE"}, 'org': "O",
                'isp': "I", 'timestamp': "T", 'hostnames': ["h"], 'asn': "AS1"}
        ok, a = {'success': True}, "/shodan/alert/%s" % ID
        with http_server({
            'GET /api-info': {'plan': "corp"}, 'GET /notifier/' + ID: {'id': ID}, 'PUT /notifier/' + ID: ok,
            'GET /notifier/default': {'id': "default"}, 'POST /shodan/alert': ok, 'POST ' + a: ok, 'DELETE ' + a: ok,
            'PUT %s/notifier/default' % a: ok, 'PUT %s/trigger/any' % a: ok, 'DELETE %s/trigger/any' % a: ok,
            'GET /shodan/alert/info': lambda r: {'n': len(reqs)}, 'GET /shodan/data/raw': [], 'POST /shodan/scan': ok,
            'GET /shodan/host/search': {'matches': [host, dict(host, port=22)]}, 'GET /shodan/protocols': {'http': ""},
            'POST /shodan/scan/internet': ok, 'PUT /org/member/u': ok, 'DELETE /org/member/u': ok, 'GET /shodan/scans': ok,
            'GET /dns/resolve': {'a.com': "1.1.1.1", 'b.com': "2.2.2.2"},
        }) as (url, reqs), in_tmp_dir():
            with ShodanBot("KEY", url=url, disable_time_throttling=True) as bot:
                self.assertRaises(APIError, bot.org.member.add, "u")
                self.assertRaises(APIError, bot.shodan.host.search, "x", page=2)
                self.assertEqual(list(bot.hosts_from_list("1.2.3.4")), ["1.2.3.4"])
                with open("list", 'w') as f:
                    f.write("1.2.3.4\n\n")
                services = bot.hosts_from_file("list")['1.2.3.4']['Services']
                self.assertEqual([s['Port'] for s in services], ["tcp/22", "tcp/80"])
                self.assertEqual(len(bot.hosts_from_list("1.2.3.4", "1.2.3.4")), 1)
                with self.assertLogs(bot._logger, "WARNING"), \
                     patch.object(ShodanAPI, "_request", lambda s, *a, **k: setattr(s, "_json", {'matches': [host], 'total': 9})):
                    bot.hosts_from_list("1.2.3.0/24")  # only the first page is retrieved
                bot.info()
                self.assertFalse(bot.public)
                bot.shodan.host.search("port:80", "org", ("asn", 5), page=2)
                self.assertEqual(reqs[-1]['query'], "key=KEY&query=port%3A80&page=2&minify=False&facets=org%2Casn%3A5")
                self.assertEqual(bot.notifier(ID), {'id': ID})
                self.assertEqual(bot.notifier("default"), {'id': "default"})
                self.assertRaises(ValueError, bot.notifier, "bad")
                bot.notifier.edit(ID, to="x")
                self.assertEqual((reqs[-1]['body'], reqs[-1]['headers']['Content-Type']),
                                 (b"to=x", "application/x-www-form-urlencoded"))
                alerts = bot.shodan.alerts()
                self.assertEqual(bot.shodan.alerts(), alerts)
                filters = {'ip': ["1.2.3.0/24"]}
                bot.shodan.alert.new("test", filters, 10)
                self.assertEqual(json.loads(reqs[-1]['body']), {'name': "test", 'filters': filters, 'expires': 10})
                self.assertNotEqual(bot.shodan.alerts(), alerts)
                self.assertRaises(ValueError, bot.shodan.alert.new, "test")
                for f, args in [(bot.shodan.alert.edit, (ID, filters)), (bot.shodan.alert.notifier, (ID, "default")),
                                (bot.shodan.alert.trigger, (ID, "any")), (bot.shodan.alert.trigger.delete, (ID, "any")),
                                (bot.shodan.alert.delete, (ID, )), (bot.org.member.add, ("u", True)),
                                (bot.org.member.delete, ("u", )), (bot.shodan.scan.internet, (80, "http"))]:
                    for _ in range(2):  # these must not be cached
                        n = len(reqs)
                        self.assertEqual(f(*args), ok)
                        self.assertGreater(len(reqs), n)
                self.assertRaises(ValueError, bot.shodan.scan.internet, 80, "bad")
                bot.shodan.alert.new("test", filters)
                self.assertEqual(json.loads(reqs[-1]['body']), {'name': "test", 'filters': filters})
                bot.shodan.host.search("port:22")
                self.assertNotIn("facets", reqs[-1]['query'])
                bot.shodan.scan.new("1.2.3.0/24", "1.1.1.1")
                self.assertEqual(reqs[-1]['body'], b"ips=1.2.3.0%2F24%2C1.1.1.1")
                self.assertEqual(bot.shodan.scans(), ok)
                self.assertEqual(bot.shodan.dataset("raw"), [])
                self.assertEqual(bot.dns.resolve("a.com", "b.com"), {'a.com': "1.1.1.1", 'b.com': "2.2.2.2"})
                self.assertRaises(ValueError, bot.dns.reverse, "bad")

    def test_shodan_others(self):
        with http_server({'GET /api/count': {'total': 1}, 'GET /api/search': {'matches': []},
                          'GET /shodan/ports/80,443': '{"port": 80}\n\n{"port": 443}\n',
                          'GET /shodan/custom': lambda r: '{"q": "%s"}' % r['query'],
                          'GET /shodan/banners': (401, {'error': "no access"})}) as (url, reqs):
            a = ShodanExploitsAPI("KEY", url=url, disable_time_throttling=True)
            self.assertEqual(a.exploits.count("x", "type"), {'total': 1})
            self.assertEqual(a.exploits.count("x"), {'total': 1})
            self.assertNotIn("facets", reqs[-1]['query'])
            self.assertEqual(a.exploits.search("x"), {'matches': []})
            a = ShodanStreamAPI("KEY", url=url, disable_time_throttling=True)
            self.assertEqual([b['port'] for b in a.ports(80, 443)], [80, 443])
            self.assertEqual(list(a.custom("a:b")), [{'q': "key=KEY&query=a%3Ab"}])
            with self.assertRaisesRegex(APIError, "no access"):
                next(a.banners())
            for f, args in [(a.alerts, ()), (a.alerts, (ID, )), (a.asn, ("AS1", )), (a.countries, ("BE", )),
                            (a.vulns, ("CVE-1", ))]:
                self.assertRaises(APIError, next, f(*args))


class TestVirusTotal(BaseTestCase):
    def test_virustotal(self):
        h, p, ok = "a" * 32, "/vtapi/v2/", {'response_code': 1}
        with http_server({
            'GET %sfile/report' % p: ok, 'GET %surl/report' % p: ok, 'GET %sdomain/report' % p: ok, 'GET %sfile/scan/upload_url'
            % p: lambda r: {'upload_url': url + "/upload"}, 'POST /upload': {'big': True}, 'POST %sfile/scan' % p: ok,
            'GET %sip-address/report' % p: (204, ""), 'POST %surl/scan' % p: ok, 'POST %sfile/rescan' % p: ok,
            'GET %scomments/get' % p: ok, 'POST %scomments/put' % p: ok, 'GET %sfile/download' % p: b"\x00MZ",
            'GET %sfile/network-traffic' % p: b"PCAP", 'GET %sfile/behaviour' % p: ok, 'GET %surl/feed' % p: b"BZh",
        }) as (url, reqs), in_tmp_dir():
            a = VirusTotalAPI("KEY", url=url, disable_time_throttling=True)
            self.assertRaises(APIError, a.file.download, h)
            with open("big", 'wb') as f:
                f.truncate(33 * 1024 * 1024)
            self.assertRaises(APIError, a.file.scan, "big")
            a = VirusTotalAPI("KEY", public=False, url=url)
            for f, args in [(a.file.report, (h, True)), (a.url.report, ("http://x", True, True)), (a.file.rescan, (h, )),
                            (a.domain.report, ("example.com", )), (a.comments.get, (h, "1")), (a.file.behaviour, (h, )),
                            (a.comments.put, (h, "text")), (a.url.scan, ("http://x", ))]:
                self.assertEqual(f(*args), ok)
                self.assertIn("apikey=KEY", reqs[-1]['query'])
            self.assertEqual(reqs[-1]['headers']['Content-Type'], "application/x-www-form-urlencoded")
            self.assertEqual([a.file.download(h), a.file.traffic(h), a.url.feed("20200101T0000")],
                             [b"\x00MZ", b"PCAP", b"BZh"])
            with open("small", 'wb') as f:
                f.write(b"content")
            self.assertEqual(a.file.scan("small"), ok)
            self.assertTrue(reqs[-1]['headers']['Content-Type'].startswith("multipart/form-data; boundary="))
            self.assertEqual(a.file.scan("big"), {'big': True})
            with self.assertRaisesRegex(APIError, "rate limit"):
                a.ip.report("1.2.3.4")
            self.assertRaises(ValueError, a.file.behaviour, "bad")


class TestDiscontinuedServices(BaseTestCase):
    """ The clients that are disabled are tested with their constructor replaced, in case their service comes back. """
    def test_ghostproject(self):
        class Bot(GhostProjectBot):
            def __init__(self, url):
                API.__init__(self, None, url=url, disable_time_throttling=True)
        replies = {
            'a@example.com': '"Time: 0.1<br>\\na@example.com:p1\\na@example.com:p:2\\n"',
            'b@example.com': '"Time: 0.1<br>\\nError: No results found\\n"',
            'c@example.com': '"Time: 0.1<br>\\nError: Broken\\n"', 'd@example.com': "Banned",
        }
        with http_server({'POST /x000x1337.php': lambda r: replies.get(
            parse_qs(r['body'].decode())['param'][0], (503, ""))}) as (url, reqs), in_tmp_dir(), \
             patch("pybots.bots.security.ghostproject.sleep") as sleep:
            bot, found = Bot(url), {'a@example.com': ["p1", "p:2"]}
            self.assertEqual(bot.check_from_list("a@example.com", "b@example.com"), found)
            with open("list", 'w') as f:
                f.write("a@example.com\nb@example.com\n")
            self.assertEqual(bot.check_from_file("list"), found)
            for email, error in [("c", "Broken"), ("d", "Banned"), ("e", "Service Unavailable")]:
                sleep.reset_mock()
                with self.assertRaisesRegex(APIError, error):
                    bot.check_from_list(email + "@example.com")
                self.assertEqual(sleep.call_count, 5)
            self.assertRaises(ValueError, bot.search, "bad")

    def test_haveibeensold(self):
        class Bot(HaveIBeenSoldBot):
            def __init__(self, url):
                API.__init__(self, None, url=url)

        def reply(r):
            q = {k: v[0] for k, v in parse_qs(r['body'].decode()).items()}
            if q['action'] != "check":
                return {'status': "success", 'data': q['action']}
            return {'a@example.com': {'status': "success", 'data': ["list"]}, 'b@example.com':
                    {'status': "success", 'data': []}}.get(q['email'], {'status': "error", 'data': "E_BAD_THING"})
        with http_server({'POST /api/api.php': reply}) as (url, reqs), in_tmp_dir():
            bot = Bot(url)
            self.assertEqual(bot.check_from_list("a@example.com", "b@example.com", "bad"), ["a@example.com"])
            with open("list", 'w') as f:
                f.write("a@example.com\nb@example.com\n")
            self.assertEqual(bot.check_from_file("list"), ["a@example.com"])
            with self.assertRaisesRegex(APIError, "bad thing"):
                bot.check("c@example.com")
            for f, action in [(bot.add, "add"), (bot.delete, "del")]:
                self.assertEqual(f("a@example.com"), {'status': "success", 'data': action})
            self.assertRaises(ValueError, bot._request, "a@example.com", "bad")


class TestErrors(BaseTestCase):
    def test_default_credentials(self):
        classes = [CIRTnetAPI, DataRecoveryAPI, PasswordsDatabaseAPI, RouterPasswordsAPI, SaynamWebAPI]
        paths = ["/", "/passwords/", "/vendor/vendor", "/rd/default-passwords", "/site/saynamweb/password"]
        for cls in classes:
            module = sys.modules[cls.__module__]
            for status in (200, 503):  # unexpected page, then server error
                with self.subTest(cls.__name__, status=status), \
                     http_server({'GET ' + p: (status, "<p>unexpected</p>") for p in paths}) as (url, reqs):
                    with self.assertRaises(APIError):
                        cls(url=url).credentials("vendor")
                    self.assertIn(reqs[-1]['path'], paths)
                    with self.assertRaises(APIError):
                        cls(url=url).vendors
            with self.subTest(cls.__name__, status="unreachable"), self.assertRaises(APIError):
                cls(url="http://127.0.0.1:1").vendors
            with self.subTest(cls.__name__, status="unreachable"), self.assertRaises(APIError):
                cls(url="http://127.0.0.1:1").credentials("vendor")
            with self.subTest(cls.__name__, status="irrelevant"), patch.object(module, "BAD_ENTRIES", ["vendor"]), \
                 patch.object(cls, "_request"), self.assertRaisesRegex(APIError, "irrelevant"):
                cls(url="http://127.0.0.1:1").credentials("vendor")

    def test_search_skips_failing_vendors(self):
        rows = {'data': [{'user': "admin"}]}
        for cls in [CIRTnetAPI, PasswordsDatabaseAPI, RouterPasswordsAPI]:
            def request(self, vendor):
                if vendor == "bad":
                    raise APIError("bad vendor")
                return rows
            with self.subTest(cls.__name__), patch.object(cls, "_request", request), \
                 patch.object(cls, "_vendors", lambda self: {"bad": "/bad", "good": "/good"}):
                a = cls(url="http://127.0.0.1:1")
                self.assertEqual(a.search("admin"), [{'user': "admin", 'vendor': "good"}])
                self.assertRaises(APIError, a.search, "admin", vendor="bad")
        with http_server({'GET /': '<script type="application/json">[{"n": "A", "u": "/a"}]</script>', 'GET /a': "x"}) as \
             (url, _):
            self.assertRaises(APIError, RouterPasswordsAPI(url=url).credentials, "A")

    def test_passwordsdatabase_page(self):
        entry = '<tr><td><h2>%d- A default password</h2></td></tr><tr><td><p><span>Product: </span>P</p><p><span>Method: ' \
                '</span>Multi</p><p><span>Password: </span>p%d</p></td></tr>'
        page = '<table><tr><td><h1>Defaut Password List</h1></td></tr>%s<tr><td><h2>Navigation</h2></td></tr></table>' % \
               (entry % (1, 1) + entry % (2, 2))
        none = '<table><tr><td>Defaut Password List: No default password found</td></tr></table>'
        with http_server({'GET /vendor/a': page, 'GET /vendor/b': none}) as (url, _):
            a = PasswordsDatabaseAPI(url=url)
            self.assertEqual(a.credentials("A"), {'data': [{'name': "", 'method': [], 'password': "p%d" % i} for i in (1, 2)]})
            with self.assertRaisesRegex(APIError, "does not exist"):
                a.credentials("B")

    def test_passwordsdatabase_vendors(self):
        # the text can be next to the nested table instead of inside
        with http_server({'GET /': '<table><tr><td>Vendors<table><tr><td><a>A</a></td></tr></table></td></tr></table>'}) \
             as (url, _):
            self.assertEqual(PasswordsDatabaseAPI(url=url).vendors, ["A"])

    def test_datarecovery_cells(self):
        head = "<tr><th><span>Manufacturer</span></th><th><span>User</span></th></tr>"
        page = '<div class="table-responsive"><table><tbody>%s</tbody></table></div>' % (
            head + "<tr><td><span>A</span></td><td></td></tr>" + head)
        with http_server({'GET /rd/default-passwords': page}) as (url, _):
            self.assertEqual(DataRecoveryAPI(url=url).credentials("A"), {'data': [{'user': ""}]})

    def test_data_breaches(self):
        with http_server({'GET /api/v3/dataclasses': (429, {'statusCode': 429, 'message': "Slow down"})}) as (url, reqs):
            a = HaveIBeenPwnedAPI("KEY", url=url)
            with patch("time.sleep"), self.assertRaisesRegex(APIError, r"Slow down \(429\)"):
                a.dataclasses()
            self.assertGreater(len(reqs), 1)
            self.assertRaises(ValueError, a.breachedaccount, "a@example.com", truncate_response="bad")
            self.assertRaises(APIError, PwnedPasswordsAPI(url=url).count, "x")
        for response in [(200, "<p>unexpected</p>"), (503, "")]:
            with http_server({'GET /': response}) as (url, _):
                self.assertRaises(APIError, NuclearLeaksAPI, url=url)


class TestExposedDevicesEndpoints(BaseTestCase):
    def test_shodan_endpoints(self):
        a, t = "/shodan/alert/%s" % ID, {'trigger': "any", 'service': "1.1.1.1:80"}
        ignore = a + "/trigger/any/ignore/1.1.1.1:80"
        calls = [  # API call, arguments, expected request, expected parameters
            ("account.profile", (), "GET /account/profile", {}),
            ("dns.domain", ("example.com", ), "GET /dns/domain/example.com", {}),
            ("dns.reverse", ("1.1.1.1", ), "GET /dns/reverse", {'ips': "1.1.1.1"}),
            ("labs.honeyscore", ("1.1.1.1", ), "GET /labs/honeyscore/1.1.1.1", {}),
            ("notifiers", (), "GET /notifier", {}),
            ("notifier.delete", (ID, ), "DELETE /notifier/" + ID, {}),
            ("notifier.provider", (), "GET /notifier/provider", {}),
            ("org", (), "GET /org", {}),
            ("shodan.alert", (ID, ), "GET %s/info" % a, {}),
            ("shodan.alert.notifier.delete", (ID, "default"), "DELETE %s/notifier/default" % a, {}),
            ("shodan.alert.triggers", (), "GET /shodan/alert/triggers", {}),
            ("shodan.alert.trigger.ignore", (ID, ) + tuple(t.values()), "PUT " + ignore, {}),
            ("shodan.alert.trigger.ignore.delete", (ID, ) + tuple(t.values()), "DELETE " + ignore, {}),
            ("shodan.datasets", (), "GET /shodan/data", {}),
            ("shodan.host", ("1.1.1.1", True), "GET /shodan/host/1.1.1.1", {'history': "True", 'minify': "False"}),
            ("shodan.host.count", ("x", ("org", 5)), "GET /shodan/host/count", {'query': "x", 'facets': "org:5"}),
            ("shodan.host.count", ("x", ), "GET /shodan/host/count", {'query': "x"}),
            ("shodan.host.search.facets", (), "GET /shodan/host/search/facets", {}),
            ("shodan.host.search.filters", (), "GET /shodan/host/search/filters", {}),
            ("shodan.host.search.tokens", ("x", ), "GET /shodan/host/search/tokens", {'query': "x"}),
            ("shodan.ports", (), "GET /shodan/ports", {}),
            ("shodan.query", (2, "timestamp", "desc"), "GET /shodan/query",
             {'page': "2", 'sort': "timestamp", 'order': "desc"}),
            ("shodan.query.search", ("x", 1), "GET /shodan/query/search", {'query': "x", 'page': "1"}),
            ("shodan.query.tags", (5, ), "GET /shodan/query/tags", {'size': "5"}),
            ("shodan.scan", (ID, ), "GET /shodan/scan/" + ID, {}),
            ("tools.httpheaders", (), "GET /tools/httpheaders", {}),
            ("tools.myip", (), "GET /tools/myip", {}),
        ]
        routes = {request: {'request': request} for _, _, request, _ in calls}
        routes['POST /notifier'] = lambda r: {'body': r['body'].decode()}
        with http_server(routes) as (url, reqs):
            api = ShodanAPI("KEY", url=url, disable_time_throttling=True)
            api.public = False
            for name, args, request, params in calls:
                with self.subTest(name):
                    r = attrgetter(name)(api)(*args)
                    if name != "dns.reverse":  # the grouped results are filtered by IP address
                        self.assertEqual(r, {'request': request})
                    query = {k: v[0] for k, v in parse_qs(reqs[-1]['query']).items()}
                    self.assertEqual((reqs[-1]['method'] + " " + reqs[-1]['path'], query), (request, dict(params, key="KEY")))
            self.assertEqual(api.notifier.new(provider="email"), {'body': "provider=email"})
            n = len(reqs)
            for name, args in [
                ("shodan.host", ("1.1.1.1", "bad")), ("shodan.query", (1, "bad")), ("shodan.query", (1, "votes", "bad")),
                ("shodan.host.count", ("x", 5)), ("shodan.host", ("bad", )), ("dns.domain", ("bad domain", )),
                ("shodan.alert.edit", (ID, "bad")),
            ]:
                with self.subTest("bad", name=name), self.assertRaises(ValueError):
                    attrgetter(name)(api)(*args)
            self.assertEqual(len(reqs), n)  # nothing is sent if an argument is not valid

    def test_shodan_others(self):
        with http_server({'GET /api-info': {'plan': "unknown"}, 'GET /api/search': {'matches': []}, 'GET /shodan/asn/1,2':
                          '{"port": 1}'}) as (url, reqs):
            api = ShodanAPI("KEY", url=url)
            self.assertEqual(api.info(), {'plan': "unknown"})
            self.assertTrue(api.public)
            ShodanExploitsAPI("KEY", url=url, disable_time_throttling=True).exploits.search("x", "type")
            self.assertIn("facets=type", reqs[-1]['query'])
            api = ShodanStreamAPI("KEY", url=url, disable_time_throttling=True)
            self.assertEqual(list(api.asn("AS1", 2)), [{'port': 1}])
            self.assertRaises(ValueError, api.asn, "bad")
        with self.assertRaisesRegex(APIError, "No response"):
            next(ShodanStreamAPI("KEY", url="http://127.0.0.1:1", disable_time_throttling=True).banners())

    def test_censys_endpoints(self):
        calls = [
            ("account", (), "GET /api/v1/account"), ("data", (), "GET /api/v1/data"),
            ("data.series", ("my-series", ), "GET /api/v1/data/my-series"),
            ("report.certificates", ("a: b", ), "POST /api/v1/report/certificates"),
            ("report.websites", ("a: b", ), "POST /api/v1/report/websites"),
            ("search.websites", ("a: b", ), "POST /api/v1/search/websites"),
            ("view.certificate", ("1", ), "GET /api/v1/view/certificates/1"),
            ("view.website", ("example.com", ), "GET /api/v1/view/websites/example.com"),
        ]
        with http_server({request: {'request': request} for _, _, request in calls}) as (url, reqs):
            api = CensysAPI("ID", "SECRET", url=url, disable_time_throttling=True)
            for name, args, request in calls:
                with self.subTest(name):
                    self.assertEqual(attrgetter(name)(api)(*args), {'request': request})
                    self.assertTrue(reqs[-1]['headers']['Authorization'].startswith("Basic "))
            n = len(reqs)
            for name, args in [
                ("report.websites", ("a: b", None, 501)), ("report.websites", ("a: b", "Bad field")),
                ("search.websites", ("a: b", 1, None, "bad")), ("search.websites", ("bad", )),
                ("data.series.result", ("my-series", "bad")),
            ]:
                with self.subTest("bad", name=name), self.assertRaises(ValueError):
                    attrgetter(name)(api)(*args)
            self.assertRaises(ValueError, api._view, "bad", "1")
            self.assertRaises(ValueError, api._CensysAPI__validate, domain="bad domain")
            self.assertEqual(len(reqs), n)

    def test_censys_bot(self):
        def certificates(r):
            q = json.loads(r['body'])
            if q['query'] == "none.com":
                return {'status': "ok", 'metadata': {'count': 0, 'pages': 0}, 'results': []}
            return {'status': "ok", 'metadata': {'count': 2, 'pages': 2, 'page': q['page']}, 'results': [
                {'parsed.subject_dn': "CN=example.com", 'parsed.names': [], 'tags': ["expired"] if q['page'] == 1 else [],
                 'parsed.issuer_dn': "CN=CA", 'parsed.fingerprint_sha256': str(q['page'])}]}
        with http_server({'POST /api/v1/search/certificates': certificates}) as (url, _), in_tmp_dir():
            bot = CensysBot("ID", "SECRET", url=url, disable_time_throttling=True)
            with open("list", 'w') as f:
                f.write("example.com\n\n")
            certs = bot.hosts_from_domains_file("list")['example.com']
            self.assertEqual([(c['Fingerprint'], c['Expired']) for c in certs], [("1", True), ("2", False)])
            certs = bot.hosts_from_certificate("example.com", expired=False)['example.com']
            self.assertEqual([c['Fingerprint'] for c in certs], ["2"])
            self.assertRaises(NoResultError, bot.hosts_from_certificate, "none.com")
            # the page can also be given as the second argument
            r = _getall(bot.search.certificates)("example.com", 2, ["parsed"], True, True)
            self.assertEqual(sorted(x['parsed.fingerprint_sha256'] for x in r['results']), ["1", "2"])


class TestVirusTotalErrors(BaseTestCase):
    def test_errors(self):
        with http_server({}) as (url, reqs):
            a = VirusTotalAPI("KEY", public=False, url=url)
            for f, args in [(a.file.download, ("a" * 32, )), (a.url.feed, ("20200101T0000", ))]:
                with self.assertRaisesRegex(APIError, "404"):
                    f(*args)
            self.assertRaises(ValueError, a._request, "get", "bad", "report")
            self.assertRaises(ValueError, a._request, "get", "file", "bad")
