# -*- coding: UTF-8 -*-
import os
import runpy
import socket
import requests
import pybots.core.utils as utils
from email import message_from_bytes, policy
from pybots import *
from pybots.core.utils import cloudflare, ip, proxy
from unittest.mock import Mock

from .utils import *


PROXIES = '<div class="list">1.2.3.4:80#BE<br>5.6.7.8:81#US<br/>bad<br>9.9.9.9:82#BE</div><div class="list"></div>'


class TestUtils(BaseTestCase):
    def test_features(self):
        for name in utils.__all__:
            self.assertTrue(hasattr(utils, name), name)

    def test_filter_sources(self):
        sources = [(1, "http://a/x"), (2, "http://b/y")]
        self.assertEqual(utils.filter_sources(*sources, netloc="b"), [sources[1]])
        self.assertEqual(utils.filter_sources(*sources, netloc="c"), [])
        self.assertEqual(sorted(utils.filter_sources(*sources)), sources)

    def test_public_ip(self):
        self.assertIn("api.ipify.org", utils.get_my_public_ip_sources())
        with http_server({'GET /ip': "1.2.3.4\n", 'GET /json': {'ip': "5.6.7.8"}, 'GET /bad': {}}) as (url, reqs):
            text, json = (HTTPBot, url + "/ip", lambda b: b.response.text), (JSONBot, url + "/json", lambda b: b.json['ip'])
            with patch.object(ip, "MYIP_SOURCES", [text]):
                self.assertEqual(utils.get_my_public_ip(), "1.2.3.4")
                self.assertEqual(utils.get_my_public_ip(source=url[7:], proxy=url), None)  # NB: full URL as the path
                self.assertEqual(reqs[-1]['url'], url + "/ip")
                self.assertIsNone(utils.get_my_public_ip(only_https=True))
            with patch.object(ip, "MYIP_SOURCES", [json]):
                self.assertEqual(utils.get_my_public_ip(), "5.6.7.8")
            with patch.object(ip, "MYIP_SOURCES", [(JSONBot, url + "/bad", json[2]), (JSONBot, "http://127.0.0.1:1", json[2])]):
                self.assertIsNone(utils.get_my_public_ip(verbose=True))

    def test_public_proxies(self):
        self.assertEqual(utils.get_public_http_proxies_sources(), ["www.my-proxy.com"])
        self.assertEqual(utils.get_public_socks_proxies_sources(), ["www.my-proxy.com"])
        with http_server({'GET /': "", 'GET /list': PROXIES}) as (url, _), \
             patch.object(proxy.MyProxyHttp, "url", url + "/list"), \
             patch.object(proxy.MyProxySocks4, "url", url + "/list"), \
             patch.object(proxy.MyProxySocks5, "url", url + "/missing"):
            self.assertEqual(utils.find_public_http_proxies_list(),
                             ["http://1.2.3.4:80", "http://5.6.7.8:81", "http://9.9.9.9:82"])
            for country in ["US", "USA", "United States"]:
                self.assertEqual(utils.find_public_socks_proxy(country), "socks4://5.6.7.8:81")
            self.assertIsNone(utils.find_public_http_proxy("FR"))
            self.assertIsNone(utils.find_public_http_proxy(netloc="unknown"))
            self.assertRaises(ValueError, utils.find_public_http_proxy, "Nowhere")


class TestMixins(BaseTestCase):
    def test_compatibility(self):
        class Bad(CrawlerMixin, TCPBot):
            pass
        self.assertRaises(Exception, Bad, "127.0.0.1", 1)

    def test_crawler(self):
        class Bot(CrawlerMixin, HTTPBot):
            pass
        pages = {
            'GET /':  '<a href="/a">a</a><a href="b#x">b</a><a name="x">x</a><a href="http://other.invalid/">o</a>'
                      '<a href="mailto:a@b.c">m</a>',
            'GET /a': '<a href="/">home</a><a href="/missing">404</a><a href="/f">f</a>', 'GET /b': '<a href="/b">b</a>',
            'GET /f': (200, b"\x00", {'Content-Type': "application/octet-stream"}),
        }
        with http_server(pages) as (url, reqs):
            crawled = Bot(url).crawl(google_bot=True)
            self.assertEqual(crawled, [url, url + "/a", url + "/b", url + "/", url + "/f"])
            self.assertEqual({r['path'] for r in reqs}, {"/", "/a", "/b", "/f", "/missing"})
            self.assertTrue(all("Googlebot" in r['headers']['User-Agent'] for r in reqs))
            self.assertEqual(Bot(url).crawl("/a", max_pages=1, random_uagent=True), [url + "/a"])

    def test_downloader(self):
        class Bot(BulkDownloadMixin, HTTPBot):
            pass
        with http_server({'GET /d/a.txt': "a", 'GET /b.txt': "b", 'GET /': "index", 'GET /../../evil': "x",
                          'GET /evil2': "x", 'GET /../evil2': "x"}) as (url, _), in_tmp_dir():
            with open("list", 'w') as f:
                f.write("# comment\n\n/b.txt\n")
            bot = Bot(url)
            self.assertIsNone(bot.bulk_download())
            bot.bulk_download("/d/a.txt", "/d/a.txt", "/", url + "/%2e%2e/evil2", dest="out/sub", from_file="list")
            files = sorted(os.path.relpath(os.path.join(d, f), "out") for d, _, l in os.walk(".") for f in l)
            self.assertEqual(files, ["../list"] + ["sub/" + x for x in ["b.txt", "d/a-2.txt", "d/a.txt", "evil2",
                                                                      "undefined"]])
            bot.bulk_download("/b.txt", dest="list")
            for _ in range(3):
                bot.bulk_download("/b.txt", dest="again")
            self.assertEqual(sorted(os.listdir("again")), ["b-2.txt", "b-3.txt", "b.txt"])

    def test_mailer(self):
        class Bot(SendMailMixin, HTTPBot):
            pass
        log = []
        options = {'from': "a@example.com", 'to': "b@example.com"}
        with tcp_server(smtp_handler(log, extensions=b"250-AUTH PLAIN\r\n")) as port, in_tmp_dir():
            with open("file.txt", 'w') as f:
                f.write("content")
            bot, server = Bot("http://127.0.0.1"), ("127.0.0.1", port)
            self.assertEqual(bot.send_mail("<p>Hi</p>", "file.txt", mailserver=server, **options), ["b@example.com"])
            msg = message_from_bytes(next(l for l in log if l.startswith(b"From: ")), policy=policy.default)
            self.assertEqual((msg['From'], msg['To'], msg['Subject']), ("a@example.com", "b@example.com", "Bot"))
            self.assertEqual((msg.get_body().get_content_type(), msg.get_body().get_content().strip()), ("text/html", "<p>Hi</p>"))
            self.assertEqual([a.get_filename() for a in msg.iter_attachments()], ["file.txt"])
            options['from'] = "me@example.com"
            self.assertEqual(bot.send_mail("", mailserver=server, auth="pw", security="unencrypted", **options),
                             ["b@example.com"])
            # a failure does not stop the bot
            self.assertIsNone(bot.send_mail("", mailserver=server, auth="bad", **options))
            self.assertIsNone(bot.send_mail("", "missing", mailserver=server, **options))
        with socket.create_server(("127.0.0.1", 0)) as s:
            closed = s.getsockname()
        for bad in [{}, options, dict(options, mailserver=closed), {'from': "a@example.com", 'mailserver': "localhost"}]:
            self.assertIsNone(Bot("http://127.0.0.1").send_mail("", **bad))
        with patch("pybots.core.mixins.mailer.SMTPBot") as m:
            Bot("http://127.0.0.1").send_mail("", auth="pw", **{'from': "a@gmail.com", 'to': "b@example.com"})
            self.assertEqual(m.call_args[0], ("smtp.gmail.com", 587, "starttls", ("a@gmail.com", "pw")))
            Bot("http://127.0.0.1").send_mail("", mailserver="localhost", **options)
            self.assertEqual(m.call_args[0], ("localhost", None, None, None))

    def test_public_proxies(self):
        class Bot(PublicHTTPProxyMixin, HTTPBot):
            pass

        class SBot(PublicSocksProxyMixin, TCPBot):
            pass
        path = "pybots.core.mixins.proxy."
        with patch(path + "get_my_public_ip", return_value="1.2.3.4"), \
             patch(path + "find_public_http_proxy", return_value="http://p:1"):
            bot = Bot("http://127.0.0.1")
            bot.set_public_proxy()
            self.assertEqual(bot.session.proxies, {'http': "http://p:1", 'https': "http://p:1"})
            bot.set_public_proxy("http://p:2")
            self.assertEqual(bot.session.proxies['http'], "http://p:2")
        with tcp_server(lambda c: c.recv(1)) as port:
            bot = SBot("127.0.0.1", port)
            with patch(path + "find_public_socks_proxy", return_value="socks4://p:1"), patch.object(bot, "connect") as m:
                bot.set_public_proxy(country="BE")
                self.assertTrue(m.called)
                self.assertEqual((bot._proxy.scheme, bot._proxy.port), ("socks4", 1))
            with patch(path + "find_public_socks_proxy", return_value=None):
                self.assertIsNone(bot.set_public_proxy())

    def test_no_public_proxy(self):
        class Bot(PublicHTTPProxyMixin, HTTPBot):
            pass
        bot = Bot("http://127.0.0.1")
        with patch("pybots.core.mixins.proxy.find_public_http_proxy", return_value=None):
            self.assertIsNone(bot.set_public_proxy())
        self.assertEqual(bot.session.proxies, {})
        self.assertRaises(ValueError, proxy.PublicProxyList)

        class Source(proxy.PublicProxyList):
            url = "http://www.example.com/list"
        self.assertEqual(Source(test=False).get(), [])


class TestCloudflare(BaseTestCase):
    """ Selenium is replaced by a fake module, hence this does not require any browser. """
    def _selenium(self, cookies):
        driver = Mock()
        driver.get_cookies.side_effect = cookies
        driver.execute_script.return_value = "UA"
        webdriver = Mock(spec=["Firefox", "FirefoxOptions", "Chrome", "ChromeOptions"])
        webdriver.Firefox.return_value = webdriver.Chrome.return_value = driver
        for p in [patch.object(cloudflare, "webdriver", webdriver, create=True),
                  patch.object(cloudflare, "enabled", True), patch.object(cloudflare, "sleep")]:
            p.start()
            self.addCleanup(p.stop)
        return webdriver, driver

    def test_clearance(self):
        cookie = {'name': "cf_clearance", 'value': "x", 'expiry': 1, 'sameSite': "None", 'httpOnly': True}
        webdriver, driver = self._selenium([[], [dict(cookie)], [dict(cookie)]] * 2)
        with in_tmp_dir() as tmp:
            cookies, uagent = cloudflare.get_clearance("http://target.invalid", executable_paths=[tmp, "/missing"])
            self.assertIn(tmp, os.environ['PATH'].split(":"))
            self.assertNotIn("/missing", os.environ['PATH'].split(":"))
        self.assertEqual(uagent, "UA")
        self.assertEqual(cookies, [{'name': "cf_clearance", 'value': "x", 'expires': 1, 'rest': {'httpOnly': True}}])
        requests.Session().cookies.set(**cookies[0])  # compatible with requests
        webdriver.FirefoxOptions().add_argument.assert_called_once_with("-headless")
        cloudflare.get_clearance("http://target.invalid", "chrome")
        webdriver.ChromeOptions().add_argument.assert_called_once_with("--headless=new")
        self.assertEqual(driver.quit.call_count, 2)

    def test_failures(self):
        _, driver = self._selenium(lambda: [])
        with self.assertRaisesRegex(ValueError, "Could not retrieve"):
            cloudflare.get_clearance("http://target.invalid", timeout=0)
        self.assertTrue(driver.quit.called)  # the browser must not be left open
        with self.assertRaisesRegex(ValueError, "not supported"):
            cloudflare.get_clearance("http://target.invalid", "bad")
        with patch.dict("sys.modules", selenium=Mock()):
            self.assertTrue(runpy.run_path(cloudflare.__file__)['enabled'])
        with patch.object(cloudflare, "enabled", False):
            self.assertRaises(ImportError, cloudflare.get_clearance, "http://target.invalid")
