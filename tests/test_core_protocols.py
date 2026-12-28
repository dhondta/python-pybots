# -*- coding: UTF-8 -*-
import io
import os
import signal
import socket
import sys
import threading
import time
from contextlib import contextmanager
from email import message_from_bytes, policy
from pybots import FTPBot, ProcessBot, SMTPBot, TelnetBot, UDPBot
from tempfile import TemporaryDirectory
from unittest import skipIf

from .utils import *


@contextmanager
def udp_server(answer):
    """ Start a UDP server sending back the datagrams returned by the given function. """
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))

        def serve():
            while True:
                data, addr = s.recvfrom(65535)
                if data == b"stop":
                    return
                for d in answer(data):
                    s.sendto(d, addr)
        t = threading.Thread(target=serve, daemon=True)
        t.start()
        try:
            yield s.getsockname()[1]
        finally:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as c:
                c.sendto(b"stop", s.getsockname())
            t.join(5)


class TestUDPBot(BaseTestCase):
    def test_exchange(self):
        answers = {b"hello\n": [b"hi\n"], b"split\n": [b"", b"a\n", b"b\n"], b"big": [b"x" * 5000], b"none": []}
        with udp_server(lambda d: answers[d]) as port:
            with UDPBot("127.0.0.1", port, timeout=2) as bot:
                self.assertEqual(bot.send_receive("hello"), "hi\n")
                self.assertEqual(bot.send_receive("split"), "a\n")  # an empty datagram is not the end
                self.assertEqual(bot.read(), "b")
                bot.write("big", eol="")
                self.assertEqual(len(bot.read()), 5000)
                bot.socket.settimeout(.05)
                bot.write("none", eol="")
                self.assertEqual((bot.read(), bot.read_until("x")), ("", ""))
                self.assertEqual(bot.send_receive("hello"), "hi\n")  # still usable after a timeout
            self.assertIsNone(bot.socket)

    def test_closed_port(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        bot = UDPBot("127.0.0.1", port)
        bot.write("hello")
        self.assertEqual(bot.read(), "")
        self.assertIsNone(bot.socket)
        with patch("socket.socket.connect", side_effect=OSError), self.assertRaises(SystemExit):
            UDPBot("127.0.0.1", port)

    def test_proxy(self):
        with patch.dict("os.environ", {'socks_proxy': "socks5://127.0.0.1:1"}):
            self.assertRaises(SystemExit, UDPBot, "127.0.0.1", 9)  # never bypass the proxy silently
            UDPBot("127.0.0.1", 9, no_proxy=True).close()


class TestTelnetBot(BaseTestCase):
    def test_negotiation(self):
        answers, done = [], threading.Event()

        def server(conn):
            conn.sendall(b"\xff\xfb\x01\xff\xfb\x03\xff\xfd\x18\xff\xfb\x05\xff\xfc\x07\xff\xfe\x07")  # no text yet
            answers.append(recv_until(conn, b"\xff\xfe\x05"))
            # parameters holding an escaped byte, another command, "\r\0" and an escaped byte
            conn.sendall(b"\xff\xfa\x18\x01\xff\xff\xf0x\xff\xf0a\xff\xf1b\r\x00c\xff\xff\r\n")
            for chunk in [b"d\xff", b"\xfb", b"\x01e", b"\xff\xfa\x18", b"\x01\xff\xf0f\n"]:  # split sequences
                time.sleep(.02)
                conn.sendall(chunk)
            answers.append(recv_until(conn, b"\n"))
            answers.append(recv_until(conn, b"end"))
            done.set()
        with tcp_server(server) as port:
            with TelnetBot("127.0.0.1", port, timeout=5) as bot:
                self.assertEqual(bot.read_until("\n"), "ab\rc\ufffd\r\n")
                self.assertEqual(bot.read_until("\n"), "def\n")
                bot.write("command")
                bot.write(b"\xff", eol="end")
                self.assertTrue(done.wait(5))
        # DO ECHO, DO SGA, WONT TERMINAL-TYPE, DONT STATUS ; no other answer
        self.assertEqual(answers[0], b"\xff\xfd\x01\xff\xfd\x03\xff\xfc\x18\xff\xfe\x05")
        self.assertEqual(answers[1:], [b"command\r\n", b"\xff\xffend"])

    def test_login(self):
        def server(conn):
            while True:
                conn.sendall(b"Welcome\r\nrouter login: ")
                user = recv_until(conn, b"\r\n")
                conn.sendall(b"Password: ")
                password = recv_until(conn, b"\r\n")
                if (user, password) == (b"admin\r\n", b"secret\r\n"):
                    conn.sendall(b"\r\nLast login: Mon\r\n$ ")
                    recv_until(conn, b"\r\n")
                    return
                conn.sendall(b"\r\nLogin incorrect\r\n")
        with tcp_server(server) as port:
            with TelnetBot("127.0.0.1", port, timeout=5, disp=True) as bot, patch("sys.stdout", io.StringIO()) as out, \
                 self.assertLogs(bot.logger, "DEBUG") as logs:
                bot.logger.setLevel("DEBUG")
                self.assertFalse(bot.login("admin", "wrong"))
                self.assertTrue(bot.login("admin", "secret"))
                self.assertNotIn("secret", out.getvalue() + "".join(logs.output))
        for banner in [b"", b"login: "]:
            with tcp_server(lambda c: (c.sendall(banner), banner and c.recv(10))) as port:
                self.assertFalse(TelnetBot("127.0.0.1", port, timeout=5).login("a", "b"))

    def test_split_sequences(self):
        raw = b"a\xff\xfb\x01b\xff\xfa\x18\x01\xff\xff\xf0\xff\xf0c\xff\xffd\xff\xf1e"
        with tcp_server(lambda c: recv_until(c, b"end")) as port:
            bot = TelnetBot("127.0.0.1", port)
            for i in range(len(raw) + 1):  # whatever the way the data is split
                bot._reset_decoder()
                self.assertEqual(bot._filter(raw[:i]) + bot._filter(raw[i:]), b"abc\xffde")
            bot.close()

    def test_endless_sequence(self):
        with tcp_server(lambda c: c.sendall(b"\xff\xfa" + b"x" * 100000)) as port:
            bot = TelnetBot("127.0.0.1", port, timeout=5)
            self.assertEqual(bot.read(), "")
            self.assertIsNone(bot.socket)


@skipIf(os.name == "nt", "not supported")
class TestProcessBot(BaseTestCase):
    def _python(self, code, **kwargs):
        return ProcessBot([sys.executable, "-u", "-c", code], timeout=10, **kwargs)

    def test_interaction(self):
        with self._python("while True: print(eval(input('> ')))") as bot:
            self.assertEqual(bot.read_until("> "), "> ")
            self.assertEqual(bot.send_receive("6 * 7"), "42\n")
            self.assertIsNone(bot.returncode)
            bot.connect(10)  # start it again
            self.assertEqual(bot.read_until("> "), "> ")
        self.assertIsNotNone(bot.returncode)
        bot.send_eof()

    def test_end_of_input(self):
        with ProcessBot("sort -r", timeout=10) as bot:
            bot.write("a\nb")
            bot.send_eof()
            self.assertEqual(bot.read_until("a\n"), "b\na\n")
            self.assertEqual(bot.read(), "")
            self.assertEqual(bot.write("c"), "")
        self.assertEqual(bot.returncode, 0)

    def test_output(self):
        with self._python("import os, sys; sys.stderr.write(os.environ['X'] + os.getcwd()); sys.exit(3)", cwd="/",
                          env={'X': "err"}, disp=True, prefix=True) as bot, patch("sys.stdout", io.StringIO()) as out:
            self.assertEqual(bot.read(), "err/")
            self.assertEqual(out.getvalue(), "[PRC] err/\n")
        self.assertEqual(bot.returncode, 3)

    def test_no_shell(self):
        with in_tmp_dir(), ProcessBot("echo $HOME ; touch evil", timeout=10) as bot:
            self.assertEqual(bot.read(), "$HOME ; touch evil")
            self.assertEqual(os.listdir("."), [])
        self.assertRaises(SystemExit, ProcessBot, "this-program-does-not-exist")

    def test_timeout(self):
        with self._python("import time; time.sleep(60)") as bot:
            bot.socket.timeout = .05
            self.assertEqual((bot.read(), bot.read_until("x")), ("", ""))
            self.assertIsNotNone(bot.socket)
            self.assertEqual(bot.write("x" * 10 ** 6), "")  # the process does not read its input
            start = time.time()
        self.assertLess(time.time() - start, 10)
        self.assertEqual(bot.returncode, -signal.SIGTERM)

    def test_stubborn_process(self):
        with self._python("import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print(1); time.sleep(60)") as b:
            self.assertEqual(b.read(), "1")
            b.socket.close(.1)
        self.assertEqual(b.returncode, -signal.SIGKILL)

    def test_large_data(self):
        # the output fills its pipe while the input is still being written
        with ProcessBot("cat", timeout=10) as bot:
            data = "0123456789" * 100000
            bot.write(data)
            self.assertEqual(bot.read_until("\n", limit=10 ** 6), data + "\n")

    def test_closed_output(self):
        with self._python("import os, sys; os.close(1); os.close(2); n = len(sys.stdin.read()); os._exit(n % 256)") as bot:
            bot.write("x" * 10 ** 6, eol="")
            bot.send_eof()
            self.assertEqual(bot.read(), "")
        self.assertEqual(bot.returncode, 10 ** 6 % 256)


class TestSMTPBot(BaseTestCase):
    def test_sendmail(self):
        log = []
        with tcp_server(smtp_handler(log)) as port, in_tmp_dir():
            for name in ["a.txt", "b.bin"]:
                with open(name, 'w') as f:
                    f.write(name)
            with SMTPBot("127.0.0.1", port) as bot:
                r = bot.sendmail(["You <you@example.com>", "refused@example.com"], "H\u00e9llo", "<b>\u00e9</b>", "a.txt", "b.bin",
                                 sender="me@example.com", cc="cc@example.com", bcc=["bcc@example.com"], html=True)
                self.assertEqual(r, ["you@example.com", "cc@example.com", "bcc@example.com"])
                raw = next(l for l in log if l.startswith(b"From: "))
                self.assertNotIn(b"bcc", raw.lower())
                msg = message_from_bytes(raw, policy=policy.default)
                self.assertEqual((msg['To'], msg['Cc'], msg['Subject']),
                                 ("You <you@example.com>, refused@example.com", "cc@example.com", "H\u00e9llo"))
                self.assertTrue(msg['Message-ID'].endswith("@example.com>"))
                self.assertEqual(msg.get_body().get_content().strip(), "<b>\u00e9</b>")
                self.assertEqual([(a.get_filename(), a.get_content_type()) for a in msg.iter_attachments()],
                                 [("a.txt", "text/plain"), ("b.bin", "application/octet-stream")])
                self.assertIsNone(bot.sendmail("refused@example.com", sender="me@example.com"))
                self.assertIsNone(bot.sendmail("you@example.com", "x", "", "missing.txt", sender="me@example.com"))
                n = len(log)
                for args, kwargs in [(("a@example.com", ), {}), (("", ), {'sender': "me@example.com"}),
                                     (("a@example.com", "x\r\nBcc: evil@example.com"), {'sender': "me@example.com"})]:
                    self.assertRaises(ValueError, bot.sendmail, *args, **kwargs)
                self.assertEqual(len(log), n)
            self.assertIn(b"quit", log[-1].lower())
            self.assertIsNone(bot.sendmail("you@example.com", sender="me@example.com"))  # closed
        self.assertRaises(ValueError, SMTPBot, "127.0.0.1", security="bad")

    def test_security(self):
        auth, ext = ("me@example.com", "pw"), b"250-AUTH PLAIN\r\n"
        with TemporaryDirectory() as tmp:
            cert, context = certificate(tmp)
            for security in ["ssl", "starttls"]:
                log = []
                e = ext + (b"250-STARTTLS\r\n" if security == "starttls" else b"")
                with self.subTest(security), tcp_server(smtp_handler(log, context, security == "ssl", e)) as port:
                    for verify in [cert, False]:
                        with SMTPBot("127.0.0.1", port, security, auth, verify=verify) as bot:
                            self.assertEqual(bot.sendmail("you@example.com", "x", "y"), ["you@example.com"])
                    # do not send the credentials if the certificate cannot be verified
                    log.clear()
                    self.assertRaises(SystemExit, SMTPBot, "127.0.0.1", port, security, auth)
                    self.assertFalse(any(l.startswith(b"AUTH") for l in log))
        log = []
        with tcp_server(smtp_handler(log, extensions=ext)) as port:
            # STARTTLS not supported by the server (or removed by an attacker)
            self.assertRaises(SystemExit, SMTPBot, "127.0.0.1", port, "starttls", auth)
            self.assertFalse(any(l.startswith(b"AUTH") for l in log))
            SMTPBot("127.0.0.1", port, auth=auth).close()
            self.assertRaises(SystemExit, SMTPBot, "127.0.0.1", port, auth=("me@example.com", "bad"))

    def test_proxy(self):
        log = []
        with tcp_server(smtp_handler([])) as port, tcp_server(socks_server(log)) as proxy, \
             patch.dict("os.environ", {'socks_proxy': "socks5://127.0.0.1:%d" % proxy}):
            with SMTPBot("target.invalid", port) as bot:
                self.assertEqual(bot.sendmail("you@example.com", sender="me@example.com"), ["you@example.com"])
        self.assertEqual(log, [("target.invalid", port)])

    def test_lost_connection(self):
        with tcp_server(lambda c: (c.sendall(b"220 test\r\n"), recv_until(c, b"\r\n"))) as port:
            bot = SMTPBot("127.0.0.1", port)
            self.assertIsNone(bot.sendmail("you@example.com", sender="me@example.com"))
            bot.close()
            self.assertIsNone(bot.smtp)


def ftp_handler(files, log, context=None):
    def handler(conn):
        state = {'tls': False, 'prot': False, 'srv': None}

        def talk(conn):
            f = conn.makefile('rb')
            send = lambda l: conn.sendall(l.encode() + b"\r\n")

            def data(content=None):
                send("150 opening (%d bytes)" % len(content or b""))
                c, _ = state['srv'].accept()
                state['srv'].close()
                c.settimeout(5)
                if state['prot']:
                    c = context.wrap_socket(c, server_side=True)
                    log.append("reused" if c.session_reused else "not reused")
                with c:
                    if content is None:
                        content = b""
                        while True:
                            d = c.recv(4096)
                            if d == b"":
                                break
                            content += d
                    else:
                        c.sendall(content)
                    if state['prot']:
                        c.unwrap()
                send("226 done")
                return content
            while True:
                verb, _, arg = f.readline().decode().strip().partition(" ")
                log.append(verb)
                if verb == "AUTH":
                    send("234 ok")
                    with context.wrap_socket(conn, server_side=True) as tls:
                        state['tls'] = True
                        return talk(tls)
                elif verb == "USER":
                    send("331 password")
                elif verb == "PASS":
                    send("530 bad" if arg == "bad" else "230 ok")
                elif verb == "PROT":
                    state['prot'] = True
                    send("200 ok")
                elif verb in ["PASV", "EPSV"]:
                    state['srv'] = socket.create_server(("127.0.0.1", 0))
                    port = state['srv'].getsockname()[1]
                    # the address is wrong on purpose
                    send("227 ok (10,0,0,1,%d,%d)" % (port >> 8, port & 255) if verb == "PASV" else "229 ok (|||%d|)" % port)
                elif verb == "NLST":
                    if arg == "/empty":
                        state['srv'].close()
                        send("550 No files found")
                    elif arg == "/missing":
                        state['srv'].close()
                        send("550 No such directory")
                    else:
                        data("".join("%s\r\n" % x for x in [".", *files]).encode())
                elif verb == "RETR":
                    if arg == "/refused":
                        state['srv'].close()
                        send("200 what ?\r\n200 again")
                    elif arg in files:
                        data(files[arg])
                    else:
                        state['srv'].close()
                        send("550 missing")
                elif verb == "STOR":
                    files[arg] = data()
                elif verb == "DELE":
                    send("250 ok" if files.pop(arg, None) is not None else "550 missing")
                elif verb == "PWD":
                    send('257 "/pub"')
                elif verb in ["QUIT", ""]:
                    send("221 bye")
                    return
                elif verb == "BAD":
                    send("500 unknown")
                elif verb == "REST":
                    send("350 ok")
                else:
                    send("200 ok")
        conn.sendall(b"220 test\r\n")
        talk(conn)
    return handler


class TestFTPBot(BaseTestCase):
    def test_files(self):
        files, log = {'/pub/a.txt': b"a" * 200000, 'empty': b""}, []
        with tcp_server(ftp_handler(files, log)) as port, in_tmp_dir():
            with FTPBot("127.0.0.1", port) as bot:
                self.assertEqual(bot.list(), ["a.txt", "empty"])
                self.assertEqual((bot.list("/empty"), bot.list("/missing")), ([], None))
                self.assertEqual(bot.get("/pub/a.txt"), files['/pub/a.txt'])
                self.assertEqual(bot.download("/pub/a.txt"), "a.txt")
                self.assertEqual(os.path.getsize("a.txt"), 200000)
                self.assertEqual(bot.download("empty", "e"), "e")
                self.assertEqual(os.path.getsize("e"), 0)
                # the existing files are not altered if this fails
                for path in ["missing", "/refused"]:
                    self.assertIsNone(bot.download(path, "a.txt"))
                self.assertEqual((os.path.getsize("a.txt"), sorted(os.listdir("."))), (200000, ["a.txt", "e"]))
                with open("e.part", 'w') as f:
                    f.write("mine")
                self.assertIsNone(bot.download("empty", "e"))
                self.assertTrue(os.path.exists("e.part"))
                self.assertEqual(bot.upload("a.txt"), "a.txt")
                self.assertEqual(files['a.txt'], files['/pub/a.txt'])
                self.assertEqual(bot.upload("e.part", "/up"), "/up")
                self.assertEqual(files['/up'], b"mine")
                self.assertIsNone(bot.upload("missing"))
                bot.connect()  # open a new session
                self.assertEqual((bot.delete("/up"), bot.delete("/up")), ("/up", None))
                self.assertEqual(bot.cwd("pub"), "/pub")
                self.assertEqual((bot.command("NOOP"), bot.command("BAD")), ("200 ok", None))
                conn, _ = bot.ftp.ntransfercmd("RETR a.txt", rest=10)
                conn.close()
            self.assertIn("REST", log)
            self.assertIsNone(bot.get("empty"))  # closed
            self.assertRaises(SystemExit, FTPBot, "127.0.0.1", port, "user", "bad")
            self.assertRaises(ValueError, FTPBot, "127.0.0.1", port, "user\r\nDELE x")

    def test_tls(self):
        files, log = {'a': b"content"}, []
        with TemporaryDirectory() as tmp:
            cert, context = certificate(tmp)
            with tcp_server(ftp_handler(files, log, context)) as port:
                for verify in [cert, False]:
                    with FTPBot("127.0.0.1", port, "user", "pass", tls=True, verify=verify) as bot:
                        self.assertEqual(bot.get("a"), b"content")
                self.assertEqual([x for x in log if "reused" in x], ["reused"] * 2)
                self.assertLess(log.index("AUTH"), log.index("USER"))
                log.clear()
                self.assertRaises(SystemExit, FTPBot, "127.0.0.1", port, "user", "pass", tls=True)
                self.assertNotIn("PASS", log)

    def test_proxy(self):
        log, commands = [], []
        with tcp_server(ftp_handler({'a': b"content"}, commands)) as port, tcp_server(socks_server(log)) as proxy, \
             patch.dict("os.environ", {'socks_proxy': "socks5://127.0.0.1:%d" % proxy}):
            with FTPBot("target.invalid", port) as bot:
                self.assertEqual(bot.get("a"), b"content")
        # both connections go through the proxy, with the name of the host
        self.assertEqual([h for h, _ in log], ["target.invalid"] * 2)

    def test_lost_connection(self):
        def server(conn):
            conn.sendall(b"220 test\r\n")
            for _ in range(2):
                recv_until(conn, b"\r\n")
                conn.sendall(b"230 ok\r\n")
        with tcp_server(server) as port:
            bot = FTPBot("127.0.0.1", port)
            self.assertIsNone(bot.list())
            bot.close()
            self.assertIsNone(bot.ftp)
