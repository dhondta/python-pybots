# -*- coding: UTF-8 -*-
import base64
import inspect
import os
import subprocess
import sys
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
            with PostBinBot() as bot:  # the bins are kept by default
                bot.bin("8-8")
                n = len(reqs)
            self.assertEqual(len(reqs), n)
        with http_server({}) as (url, _), patch.object(postbin, "URL", url + "/"):
            self.assertIsNone(PostBinBot().create())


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
            self.assertIsNone(bot._GitRecoveryBot__fetch_commits("main"))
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
            bot._GitRecoveryBot__recover_source("missing")
            self.assertFalse(os.path.exists("missing"))
            bot._GitRecoveryBot__fetch_commits("other")
        with in_tmp_dir():
            bot = GitRecoveryBot("http://127.0.0.1:1")
            bot._GitRecoveryBot__fetch_file("HEAD")  # server not available
            self.assertFalse(os.path.exists(".git/HEAD"))

    def _repository(self, commits):
        """ Create a repository from a list of lists of files and get the related routes for the HTTP server. """
        def git(*args):
            subprocess.run(["git", "-C", "src", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True,
                           capture_output=True)
        os.mkdir("src")
        git("init", "-b", "main")
        for i, files in enumerate(commits):
            for name in files:
                path = os.path.join("src", name)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, 'w') as f:
                    f.write("%s %d" % (name, i))
            git("add", ".")
            git("commit", "--allow-empty", "-m", str(i))
        git("tag", "-a", "v1", "-m", "v1")
        routes = {}
        for d, _, files in os.walk("src/.git"):
            for name in files:
                path = os.path.join(d, name)
                with open(path, 'rb') as f:
                    routes["GET /" + os.path.relpath(path, "src")] = routes["HEAD /" + os.path.relpath(path, "src")] = f.read()
        os.mkdir("dst")
        os.chdir("dst")
        return routes

    def test_file_names(self):
        names = ["\u00e9.txt", "a*.txt", "ab.txt", ":x", 'q".txt', "-f", "d/e/f/g.txt"]
        with in_tmp_dir():
            routes = self._repository([names])
            with http_server(routes) as (url, reqs):
                bot = GitRecoveryBot(url)
                bot.checkout()
                self.assertEqual(sorted(bot.files), sorted(names))
                for name in names:
                    with open(name) as f:
                        self.assertEqual(f.read(), name + " 0")
                paths = [r['path'] for r in reqs if "/objects/" in r['path']]
                self.assertEqual(len(paths), len(set(paths)))  # nothing is downloaded twice
                tag = routes["GET /.git/refs/tags/v1"].decode().strip()
                self.assertEqual(bot._GitRecoveryBot__fetch_objects(tag), None)
                self.assertEqual(len(bot._GitRecoveryBot__references(tag)), 1)
                # when it is executed again, only the missing files are requested
                n = len(reqs)
                os.remove("ab.txt")
                GitRecoveryBot(url).checkout()
                self.assertTrue(os.path.exists("ab.txt"))
                self.assertFalse(any("/objects/" in r['path'] for r in reqs[n:]))

    def test_unrecoverable_file(self):
        with in_tmp_dir():
            routes = self._repository([["a", "b", "c"]])
            blob = subprocess.run(["git", "-C", "../src", "rev-parse", "HEAD:b"], capture_output=True, text=True).stdout
            for m in ("GET", "HEAD"):
                del routes["%s /.git/objects/%s/%s" % (m, blob[:2], blob[2:].strip())]
            with http_server(routes) as (url, _):
                GitRecoveryBot(url).checkout()
                self.assertEqual(sorted(os.listdir(".")), [".git", "a", "c"])

    def test_long_history(self):
        # more commits than the recursion limit
        limit = sys.getrecursionlimit()
        with in_tmp_dir():
            routes = self._repository([["a"]] + [[]] * 60)
            # without the logs, each commit is only known from the next one
            routes = {k: v for k, v in routes.items() if "/logs/" not in k}
            with http_server(routes) as (url, _):
                bot = GitRecoveryBot(url)
                bot._GitRecoveryBot__fetch_files("main")
                depth = len(inspect.stack())
                sys.setrecursionlimit(depth + 60)
                try:
                    bot._GitRecoveryBot__fetch_commits("main")
                finally:
                    sys.setrecursionlimit(limit)
                bot.checkout()
            n = subprocess.run(["git", "rev-list", "--count", "HEAD"], capture_output=True, text=True).stdout
            self.assertEqual(n.strip(), "61")

    def test_malicious_reference(self):
        # the content of a reference is used in file paths ; it must not allow to write outside of the repository
        evil = "../../../evil"
        routes = {m + " " + p: r for m in ("GET", "HEAD") for p, r in [
            ("/.git/refs/heads/main", evil), ("/.git/objects/..//../../evil", "x"), ("/.git/objects/../../../evil", "x"),
            ("/.git/evil", "x"), ("/evil", "x"),
        ]}
        with in_tmp_dir() as tmp, http_server(routes) as (url, _):
            os.makedirs("a/b")
            os.chdir("a/b")
            GitRecoveryBot(url).checkout()
            self.assertEqual([os.path.join(d, f) for d, _, l in os.walk(tmp) for f in l if f == "evil"], [])
