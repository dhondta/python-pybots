# -*- coding: UTF-8 -*-
import requests
from pybots import HTTPBot, JSONBot

from .utils import *


class TestWebBots(BaseTestCase):
    def test_http_bot(self):
        with http_server({'GET /': "<p>Hello</p>", 'GET /utf8': "<meta charset='utf-8'/><p>\u00e9</p>", 'POST /form': lambda r: r['body']}) as (url, reqs):
            with HTTPBot(url, auth=("user", "pass")) as bot:
                self.assertEqual(bot.get().soup.p.text, "Hello")
                self.assertEqual(bot.get("/utf8").soup.p.text, "\u00e9")
                self.assertTrue(reqs[-1]['headers']['Authorization'].startswith("Basic "))
                # only the encodings that can be decoded are advertised
                self.assertEqual(reqs[-1]['headers']['Accept-Encoding'],
                                 requests.utils.default_headers()['Accept-Encoding'])
                headers = {'X-Test': "1"}
                bot.post("/form", {'a': "1"}, headers, random_uagent=True)
                self.assertEqual(bot.response.text, "a=1")
                self.assertEqual(reqs[-1]['headers']['X-Test'], "1")
                self.assertEqual(headers, {'X-Test': "1"})
                bot.post("/form", b"\x00\xff")
                self.assertEqual(reqs[-1]['body'], b"\x00\xff")
                bot.head("/")
                self.assertEqual(reqs[-1]['method'], "HEAD")
                bot.cookie = "a=b"
                self.assertEqual(bot.cookie, "a=b")
                bot.get("/")
                self.assertEqual(reqs[-1]['headers']['Cookie'], "a=b")
                bot.get("/", data=[])
                bot.request("/", data=["bad"])
                self.assertIsNone(bot.response)
        self.assertRaises(ValueError, HTTPBot, "bad")

    def test_json_bot(self):
        with http_server({'GET /': {'a': 1}, 'GET /bad': "not JSON"}) as (url, reqs):
            with JSONBot(url) as bot:
                self.assertEqual(bot.get("/").json, {'a': 1})
                self.assertIsNone(bot.get("/bad").json)
                bot.get("/")
            bot = JSONBot(url)
            bot.get("/")
        bot.get("/")  # the server is stopped ; the previous result must not be kept
        self.assertIsNone(bot.json)

    def test_download(self):
        with http_server({'GET /': "<p>page</p>", 'GET /f.bin': b"\x00\x01"}) as (url, _), in_tmp_dir():
            with HTTPBot(url) as bot:
                bot.get("/")
                self.assertEqual(bot.download("/f.bin"), "f.bin")
                with open("f.bin", 'rb') as f:
                    self.assertEqual(f.read(), b"\x00\x01")
                self.assertEqual(bot.soup.p.text, "page")  # the last page is still available after a download
                self.assertIsNone(bot.retrieve("/missing"))

    def test_proxies(self):
        with http_server({'GET http://target.invalid/': "proxied", 'GET /': "direct"}) as (url, reqs):
            with patch.dict("os.environ", {'http_proxy': url, 'no_proxy': "127.0.0.1"}):
                self.assertEqual(HTTPBot("http://target.invalid/").get().response.text, "proxied")
                self.assertEqual(HTTPBot(url).get().response.text, "direct")
            bot = HTTPBot("http://target.invalid/")
            self.assertEqual(bot.get(proxies={'http': url}).response.text, "proxied")

    def test_certificate_verification(self):
        calls = []

        def send(self, request, **kwargs):
            calls.append(kwargs['verify'])
            if kwargs['verify']:
                raise requests.exceptions.SSLError
            r = requests.Response()
            r.status_code = 200
            return r
        bot = HTTPBot("https://target.invalid")
        with patch("requests.Session.send", send):
            self.assertEqual(bot.get().response.status_code, 200)
            self.assertEqual(calls, [True, False])
            bot.get(verify=True)  # no fallback when the verification is explicitly requested
            self.assertIsNone(bot.response)
            self.assertEqual(calls, [True, False, True])

        def fail(self, request, **kwargs):
            calls.append(kwargs['verify'])
            raise requests.exceptions.ConnectionError
        calls.clear()
        with patch("requests.Session.send", fail):
            bot.post(data={'a': "1"})
        self.assertEqual(calls, [True])  # not sent again

    def test_bad_requests(self):
        with http_server({'GET /': "x"}) as (url, reqs):
            bot = HTTPBot(url)
            bot.request("/", aheaders="bad")
            self.assertIsNone(bot.response)
            bot.request("/", method="BAD")
            self.assertIsNone(bot.response)
            self.assertEqual(reqs, [])
            bot.close()
            bot.close()  # closing twice has no effect
            self.assertIsNone(bot.cookie)

    def test_json_charset(self):
        for ctype, body, expected in [("text/html", "\u00e9", "\u00e9"), ("application/json", "\u00e9", "\u00e9"),
                                      ("application/json; charset=latin-1", b"\xe9", "\u00e9"),
                                      ("text/html", b"\xe9", "\u00e9")]:
            body = b'{"a": "' + (body.encode() if isinstance(body, str) else body) + b'"}'
            with self.subTest(ctype), http_server({'GET /': (200, body, {'Content-Type': ctype})}) as (url, _):
                self.assertEqual(JSONBot(url).get("/").json, {'a': expected})

    def test_request_logging(self):
        with http_server({'POST /': "ok"}) as (url, _):
            bot = HTTPBot(url)
            with self.assertLogs(bot.logger, "DEBUG") as logs:
                bot.post("/", {'secret': "1"})
            self.assertIn("secret=1", "\n".join(logs.output))
            with self.assertLogs(bot.logger, "INFO") as logs:
                bot.logger.info("only")
                bot.post("/", {'secret': "1"})
            self.assertEqual(len(logs.output), 1)
