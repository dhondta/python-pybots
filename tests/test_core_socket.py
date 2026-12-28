# -*- coding: UTF-8 -*-
import io
import re
import socket
import time
from pybots import IRCBot, RootMeIRCBot, TCPBot
from pybots.core.ssocket import ProxyError, SocketBot

from .utils import *


def recv_until(conn, end):
    data = b""
    while end not in data:
        chunk = conn.recv(1024)
        if chunk == b"":
            break
        data += chunk
    return data


def echo(conn):
    conn.sendall(b"Welcome\n")
    while True:
        data = conn.recv(1024)
        if data == b"":
            return
        conn.sendall(data)


def relay_http(log, code=b"200 OK"):
    def handler(conn):
        log.append(recv_until(conn, b"\r\n\r\n"))
        conn.sendall(b"HTTP/1.1 " + code + b"\r\nVia: test\r\n\r\n")
        echo(conn)
    return handler


def relay_socks4(log):
    def handler(conn):
        log.append(conn.recv(1024))
        conn.sendall(b"\x00\x5a" + b"\x00" * 6)
        echo(conn)
    return handler


def relay_socks5(log, auth=False):
    def handler(conn):
        log.append(conn.recv(1024))
        conn.sendall(b"\x05\x02" if auth else b"\x05\x00")
        if auth:
            log.append(conn.recv(1024))
            conn.sendall(b"\x01\x00")
        log.append(conn.recv(1024))
        conn.sendall(b"\x05\x00\x00\x03\x04host\x00\x50")
        echo(conn)
    return handler


class TestSocketBots(BaseTestCase):
    def test_tcp_bot(self):
        with tcp_server(echo) as port:
            with TCPBot("127.0.0.1", port) as bot:
                self.assertEqual(bot.buffer, "")
                self.assertEqual(bot.send_receive("Hello"), "Hello\n")
                bot.write("a>b:c\n", eol="")
                self.assertEqual(bot.read_until([">"]), "a>")
                self.assertEqual(bot.read_until(re.compile(r"[:;]")), "b:")
                self.assertEqual(bot.receive(b"\n"), "c\n")
                self.assertIsNone(bot.read_until(1))
                bot.write(b"\xc3", eol=b"")  # character split over two reads
                self.assertEqual(bot.read(), "")
                bot.write(b"\xa9\xff")
                self.assertEqual(bot.receive(10), "\u00e9\ufffd")
                bot.connect()
                self.assertEqual(bot.read(), "Welcome")

    def test_end_of_connection(self):
        with tcp_server(lambda c: c.sendall(b"line\nrest")) as port:
            with TCPBot("127.0.0.1", port, disp=True, prefix=True) as bot:
                self.assertEqual(bot.read_until("missing", limit=10 ** 6), "")
                self.assertEqual(bot.buffer, "rest")
                bot.close()
                self.assertEqual((bot.write("x"), bot.read()), ("", ""))

    def test_connection_failure(self):
        with socket.create_server(("127.0.0.1", 0)) as s:
            port = s.getsockname()[1]
        self.assertRaises(SystemExit, TCPBot, "127.0.0.1", port)

    def test_timeout(self):
        with tcp_server(lambda c: c.recv(1)) as port:
            bot = TCPBot("127.0.0.1", port)
            bot.connect(timeout=.1)
            self.assertEqual(bot.read(), "")
            self.assertIsNone(bot.socket)

    def test_proxies(self):
        # NB: the target does not exist, hence it can only be reached through the proxy
        for scheme, relay, check in [
            ("http", relay_http, b"CONNECT target.invalid:80 HTTP/1.1"), ("socks4", relay_socks4, b"target.invalid\x00"),
            ("socks5", relay_socks5, b"target.invalid\x00\x50"), ("socks", relay_socks5, b"target.invalid\x00\x50"),
        ]:
            log = []
            with self.subTest(scheme), tcp_server(relay(log)) as port, \
                 patch.dict("os.environ", {'socks_proxy': "%s://127.0.0.1:%d" % (scheme, port)}):
                with TCPBot("target.invalid", 80) as bot:
                    self.assertEqual(bot.send_receive("Hello"), "Hello\n")
                self.assertIn(check, log[-1])
        log = []
        with tcp_server(relay_socks5(log, True)) as port, \
             patch.dict("os.environ", {'socks_proxy': "socks5://us%%40er:pass@127.0.0.1:%d" % port}):
            with TCPBot("127.0.0.2", 80):
                pass
            self.assertEqual(log[1], b"\x01\x05us@er\x04pass")
            self.assertIn(b"\x01\x7f\x00\x00\x02\x00\x50", log[2])
        with tcp_server(relay_http([], b"403 Forbidden")) as port, \
             patch.dict("os.environ", {'socks_proxy': "http://user:pass@127.0.0.1:%d" % port}):
            self.assertRaises(SystemExit, TCPBot, "target.invalid", 80)
        with patch.dict("os.environ", {'socks_proxy': "ftp://127.0.0.1:1"}):
            self.assertRaises(ValueError, TCPBot, "target.invalid", 80)

    def test_no_proxy(self):
        with tcp_server(echo) as port, patch.dict("os.environ", {'socks_proxy': "socks5://127.0.0.1:1"}):
            TCPBot("127.0.0.1", port, no_proxy=True).close()
            with patch.dict("os.environ", {'no_proxy': "127.0.0.1"}):
                TCPBot("127.0.0.1", port).close()

    def test_irc_bot(self):
        log = []

        def server(conn):
            recv_until(conn, b"JOIN")
            conn.sendall(b":srv NOTICE\r\nPING :abc\r\n")
            log.append(recv_until(conn, b"PONG :abc\r\n"))
            conn.sendall(b":srv 001 welcome\r\n")
            log.append(recv_until(conn, b"\r\n"))
            conn.sendall(b"PI")
            log.append(recv_until(conn, b"\r\n"))
            conn.sendall(b"NG :def\r\n")
            log.append(recv_until(conn, b"PONG :def\r\n"))
            log.append(recv_until(conn, b"QUIT"))
            conn.sendall(b"done")
        with tcp_server(server) as port:
            with IRCBot("127.0.0.1", port, channel="test") as bot:
                self.assertEqual(bot.channel, "#test")
                self.assertIn("001 welcome", bot.buffer)
                bot.buffer = ""
                bot.msg("someone", "Hello")
                self.assertEqual(bot.read(), "PI")
                bot.msg("someone", "Hello")
                self.assertEqual(bot.read(), "NG :def")
                sock = bot.socket.dup()
            with sock:
                sock.settimeout(5)
                self.assertEqual(sock.recv(4), b"done")
        self.assertIn(b"PRIVMSG someone :Hello\r\n", log[1])
        self.assertTrue(log[-1].startswith(b"QUIT"))

    def test_irc_error(self):
        def server(conn):
            recv_until(conn, b"iNOOPE\r\n")
            conn.sendall(b"ERROR :Closing link\r\n")
        with tcp_server(server) as port:
            bot = IRCBot("127.0.0.1", port)
            bot.read()
            self.assertIsNone(bot.socket)
            bot.close()

    def test_rootme_bot(self):
        def server(conn):
            recv_until(conn, b"JOIN")
            conn.sendall(b":srv Welcome\r\n")
            time.sleep(.1)  # the mode comes after the first read
            conn.sendall(b":me MODE me +x\r\n")
            recv_until(conn, b"!ep1\r\n")
            conn.sendall(b":candy PRIVMSG me :4 / 2\r\n")
            answer = recv_until(conn, b"\r\n")
            conn.sendall(b"You dit it! You can validate the challenge with the password " + answer.split()[-1])
        create = socket.create_connection
        with tcp_server(server) as port:
            with patch("socket.create_connection", lambda addr, timeout=None: create(("127.0.0.1", port), timeout)):
                with RootMeIRCBot(1, "me") as bot:
                    self.assertEqual(bot.inputs['message'], "4 / 2")
                    bot.answer = "2"
        self.assertEqual(bot.flag, "2")

    def test_proxy_failures(self):
        def relay(*replies):
            def handler(conn):
                for r in replies:
                    conn.recv(1024)
                    conn.sendall(r)
            return handler
        ok = (b"\x05\x02", b"\x01\x00")
        for url, message, handler in [
            ("http://%s", "Bad response", relay(b"not HTTP\r\n\r\n")),
            ("http://%s", "Bad response", relay(b"x" * 70000)),
            ("http://%s", "Connection closed", relay(b"")),
            ("socks4://%s", "SOCKS4 proxy returned error: 0x5b", relay(b"\x00\x5b" + b"\x00" * 6)),
            ("socks5://%s", "does not support", relay(b"\x05\xff")),
            ("socks5://u:p@%s", "authentication failed", relay(ok[0], b"\x01\x01")),
            ("socks5://u:p@%s", "SOCKS5 proxy returned error: 0x05", relay(*ok, b"\x05\x05\x00\x01")),
        ]:
            with self.subTest(message), tcp_server(handler) as port, \
                 patch.dict("os.environ", {'socks_proxy': url % ("127.0.0.1:%d" % port)}):
                bot = SocketBot("target.invalid", 80)
                with self.assertRaisesRegex(ProxyError, message):
                    bot._open(5)
        with patch.dict("os.environ", {'socks_proxy': "socks5://127.0.0.1"}):  # missing port
            self.assertRaises(ValueError, SocketBot, "target.invalid", 80)

    def test_connect(self):
        bot = SocketBot(None, None)
        bot.connect()
        self.assertIsNone(bot.socket)
        with tcp_server(echo) as port:
            bot.connect("127.0.0.1", port, blocking=False)
            self.assertFalse(bot.socket.getblocking())
            bot.connect(port=port)
            self.assertTrue(bot.socket.getblocking())
            bot.close()

    def test_write(self):
        with tcp_server(echo) as port:
            bot = TCPBot("127.0.0.1", port, disp=True, prefix=True)
            with patch("sys.stdout", io.StringIO()) as out:
                self.assertEqual(bot.write("a\nb"), "a\nb")
            self.assertEqual(out.getvalue(), "[BOT] a\n      b\n")
            self.assertEqual(bot.write("data", eol="\ud800"), "")  # cannot be encoded
            self.assertIsNotNone(bot.socket)
            bot.socket.shutdown(socket.SHUT_WR)
            with patch("sys.stdout", io.StringIO()) as out:
                self.assertEqual(bot.write("lost"), "")  # not sent, hence neither returned nor displayed
            self.assertEqual(out.getvalue(), "")
            self.assertIsNone(bot.socket)

    def test_irc_join_and_close(self):
        def server(conn):
            recv_until(conn, b"iNOOPE\r\n")
            recv_until(conn, b"JOIN #late")
            conn.sendall(b":srv joined\r\n")
            recv_until(conn, b"QUIT")
        with tcp_server(server) as port:
            bot = IRCBot("127.0.0.1", port)
            self.assertIsNone(bot.channel)
            bot.join("late")
            self.assertEqual(bot.channel, "#late")
            self.assertIn("joined", bot.buffer)
            bot.socket.shutdown(socket.SHUT_WR)  # QUIT cannot be sent anymore
            bot.close()
            self.assertIsNone(bot.socket)
