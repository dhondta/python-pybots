# -*- coding: UTF-8 -*-
import base64
import os
import subprocess
import time
from pybots import *
from pybots.bots.ctf import ringzero, zsis
from pybots.bots.utils import postbin
from unittest import skipIf
from shutil import which

from .utils import *


SID = "a" * 26


class TestCTFBots(BaseTestCase):
    def test_ringzero(self):
        img = base64.b64encode(b"IMG").decode()
        page = '<h4>Hash me</h4><div class="challenge-wrapper"><strong>Statement</strong><div class="download">' \
               '<a href="/dl/file.txt">f</a></div><div class="message">----- BEGIN MESSAGE -----<br/>abc<br/>----- END MESSAGE ' \
               '-----</div><div class="message">----- IMAGE -----<img src="data:image/png;base64,%s"/></div>' \
               '<div class="message">other</div></div><input name="csrf" class="tok"/>' \
               '<script>var x = "CSRF%%d"; $(".tok")</script>' % img
        posts = []

        def post(r):
            posts.append(r)
            return page % len(posts) + '<div class="alert-success">+1 point</div>'
        with http_server({'GET /challenges/13': page % 0, 'GET /dl/file.txt': "<p>x</p>", 'POST /challenges/13': post,
                          'GET /challenges/13/a%2Fb': '<div class="alert-info">FLAG-x</div>'}) as (url, reqs), in_tmp_dir():
            with patch.object(ringzero, "URL", url + "/challenges/"):
                with RingZer0Bot(13, SID) as bot:
                    self.assertEqual(bot.inputs, {'MESSAGE': b"abc", 'IMAGE': ".image.png"})
                    self.assertEqual(bot.downloads, ["file.txt"])
                    self.assertEqual(bot.csrf, "CSRF0")
                    bot.answer = "a/b"
                self.assertEqual(bot.flag, "FLAG-x")
                self.assertIn(b"csrf=CSRF0", posts[0]['body'])
                self.assertIn(b"csrf=CSRF1", posts[1]['body'])
                self.assertTrue(posts[0]['headers']['Referer'].endswith("/challenges/13"))
                self.assertEqual(reqs[0]['headers']['Cookie'], "PHPSESSID=" + SID)
                with open(".cookie", 'w') as f:
                    f.write("PHPSESSID=%s\n" % SID)
                self.assertEqual(RingZer0Bot(13).cookie, "PHPSESSID=" + SID)
                self.assertRaises(ValueError, RingZer0Bot, 13, "bad cookie")
        with http_server({'GET /challenges/1': "<h4>Website Login</h4>"}) as (url, _):
            with patch.object(ringzero, "URL", url + "/challenges/"), self.assertRaises(SystemExit):
                RingZer0Bot(1, SID).__enter__()

    def test_ringzero_other_pages(self):
        page = '<h4>T</h4><div class="challenge-wrapper"></div>%s<input name="csrf" class="tok"/><script>x = "C"; tok</script>'
        images = '<div class="message">----- IMAGE -----<img src="data:image/png;hex,00"/></div>' \
                 '<div class="message">----- IMAGE -----<img src="/i/img.gif"/></div>'
        for alert, points in [('<div class="alert-danger">Wrong</div>', "Wrong"), ("", None)]:
            with http_server({'GET /challenges/1': page % images, 'GET /i/img.gif': b"GIF", 'POST /challenges/1': page % alert,
                              'GET /challenges/1/x': '<div class="flag">FLAG-y</div>'}) as (url, reqs), in_tmp_dir():
                with patch.object(ringzero, "URL", url + "/challenges/"):
                    with RingZer0Bot(1, SID) as bot:
                        self.assertEqual(bot.inputs, {'IMAGE': ".image.gif"})
                        with open(".image.gif", 'rb') as f:
                            self.assertEqual(f.read(), b"GIF")
                        with self.assertLogs(bot.logger, "DEBUG") as logs:
                            bot.answer = "x"
                            bot.__exit__(None, None, None)
                    self.assertEqual(bot.flag, "FLAG-y")
                    self.assertIn(points or "No feedback notification found", "\n".join(logs.output))
                    # nothing can be submitted without an answer
                    with self.assertRaises(SystemExit):
                        with RingZer0Bot(1, SID):
                            pass

    def test_zsis(self):
        def page(r):
            return {'': "2+2", 'answer=4': "Well done!\nFLAG-{x}", 'answer=6': "?"}.get(r['query'], "Wrong answer!")
        with http_server({'GET /challenges/c.php': page}) as (url, _):
            for answer, flag in [("4", "FLAG-{x}"), ("5", None), ("6", None), (None, None)]:
                with patch.object(zsis, "URL", url + "/challenges/"):
                    with ZSISBot("c", SID) as bot:
                        self.assertEqual(bot.inputs['challenge'], "2+2")
                        bot.answer = answer
                self.assertEqual(bot.flag, flag)


class TestPostBin(BaseTestCase):
    def test_postbin(self):
        now, ids = int(time.time() * 1000), iter(["1-1", "2-2", "3-3"])
        new = lambda i, e=60000: {'binId': i, 'now': now, 'expires': now + e}
        with http_server({
            'POST /api/bin': lambda r: (201, new(next(ids))), 'GET /api/bin/9-9': new("9-9", -1), 'GET /api/bin/8-8': new("8-8"),
            'GET /api/bin/1-1/req/shift': {'body': "x"}, 'GET /api/bin/1-1/req/abc': {'body': "y"},
            'DELETE /api/bin/1-1': {}, 'DELETE /api/bin/2-2': {}, 'DELETE /api/bin/8-8': {},
        }) as (url, reqs), patch.object(postbin, "URL", url + "/"):
            other = PostBinBot()
            with PostBinBot(clean=True) as bot:
                self.assertIsNone(bot.pick())
                b = bot.create()
                self.assertEqual((b.id, b.url, b.expired), ("1-1", url + "/1-1", False))
                self.assertEqual((b.pop().body, b.request("abc").body), ("x", "y"))
                self.assertIsNone(b.request("missing"))
                self.assertIs(bot.pick(), b)
                self.assertIs(bot.bin("1-1"), b)
                bot.create()
                self.assertEqual((bot.binids, other.binids), (["1-1", "2-2"], []))
                bot.delete("2-2")
                self.assertEqual(reqs[-1]['url'], "/api/bin/2-2")
                self.assertEqual(bot.binids, ["1-1"])
                self.assertIsNone(bot.pop("missing"))
                self.assertIsNone(bot.bin("../bad"))
                bot.bin("9-9")
                self.assertIsNone(bot.bin("9-9"))
                bot.bin("8-8")
            self.assertEqual({r['url'] for r in reqs if r['method'] == "DELETE"}, {"/api/bin/%d-%d" % (i, i) for i in (1, 2, 8)})
            self.assertIsNone(b.pop())


@skipIf(which("git") is None, "git not installed")
class TestGitRecovery(BaseTestCase):
    def test_recovery(self):
        with in_tmp_dir() as tmp:
            src, dst, canary = [os.path.join(tmp, x) for x in ("src", "dst", "canary")]
            os.makedirs(os.path.join(src, "sub"))
            os.makedirs(dst)
            git = lambda *a: subprocess.run(["git", "-C", src, "-c", "user.name=t", "-c", "user.email=t@example.com", *a],
                                            check=True, capture_output=True)
            git("init", "-b", "main")
            for name, content in [("a file.txt", "v1"), ("sub/b.txt", "b"), ("a file.txt", "v2")]:
                with open(os.path.join(src, name), 'w') as f:
                    f.write(content)
                git("add", ".")
                git("commit", "-m", name)
            # a malicious server can define commands in the configuration
            with open(os.path.join(src, ".git", "config"), 'a') as f:
                f.write('\tfsmonitor = "touch %s"\n' % canary)

            def serve(path):
                def f(r):
                    with open(path, 'rb') as f:
                        return f.read()
                return f
            routes = {}
            for d, _, files in os.walk(os.path.join(src, ".git")):
                for name in files:
                    path = os.path.join(d, name)
                    for m in ("GET", "HEAD"):
                        routes["%s /repo/%s" % (m, os.path.relpath(path, src))] = serve(path)
            with http_server(routes) as (url, _):
                os.chdir(dst)
                with GitRecoveryBot(url + "/repo/") as bot:
                    self.assertRaises(ValueError, bot.checkout, "--bad")
                    bot.checkout("unknown")
                    self.assertEqual(os.listdir("."), [".git"])
                    bot.checkout()
                for name, content in [("a file.txt", "v2"), ("sub/b.txt", "b")]:
                    with open(name) as f:
                        self.assertEqual(f.read(), content)
                self.assertFalse(os.path.exists(canary))
                with open(".git/config.remote") as f:
                    self.assertIn("fsmonitor", f.read())
                # an object that cannot be retrieved must not make it loop endlessly
                os.makedirs(os.path.join(tmp, "dst2"))
                os.chdir(os.path.join(tmp, "dst2"))
                for r in [r for r in routes if "/objects/" in r]:
                    del routes[r]
                with GitRecoveryBot(url + "/repo") as bot:
                    bot.checkout()
                # do not alter an existing repository
                os.chdir(src)
                self.assertRaises(ValueError, GitRecoveryBot, url)

    def test_unavailable_git(self):
        with http_server({}) as (url, reqs), in_tmp_dir(), \
             patch("pybots.bots.utils.git.execute", side_effect=FileNotFoundError):
            bot = GitRecoveryBot(url)
            self.assertIsNone(bot.checkout())
            self.assertIsNone(bot._GitRecoveryBot__recover_source("a" * 40, "file"))
        self.assertEqual(reqs, [])

    def test_incomplete_repository(self):
        sha1 = "a" * 40
        obj = "/.git/objects/aa/" + "a" * 38
        # no log nor branch, a corrupted object and a forbidden file
        routes = {m + " " + p: r for m in ("GET", "HEAD") for p, r in [
            ("/.git/refs/heads/main", sha1), (obj, b"corrupted"), ("/.git/index", (403, "")),
        ]}
        with http_server(routes) as (url, _), in_tmp_dir():
            bot = GitRecoveryBot(url)
            bot.checkout()
            self.assertEqual(bot.commits, [sha1])
            self.assertFalse(os.path.exists(".git/index"))
            bot._GitRecoveryBot__recover_source(None, "missing")
            self.assertFalse(os.path.exists("missing"))
            bot._GitRecoveryBot__fetch_commits("other")
        with in_tmp_dir():
            bot = GitRecoveryBot("http://127.0.0.1:1")
            bot._GitRecoveryBot__fetch_file("HEAD")  # server not available
            self.assertFalse(os.path.exists(".git/HEAD"))
