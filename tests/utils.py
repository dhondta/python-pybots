# -*- coding: UTF-8 -*-
"""Local servers and helpers for the tests ; nothing is requested from the Internet.

"""
import json
import os
import shutil
import socket
import ssl
import subprocess
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase
from unittest.mock import patch


__all__ = ["certificate", "http_server", "in_tmp_dir", "patch", "recv_until", "smtp_handler", "socks_server", "tcp_server",
           "BaseTestCase"]


class BaseTestCase(TestCase):
    """ Test case that does not depend on the proxy settings of the system. """
    def setUp(self):
        env = {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}
        p = patch.dict(os.environ, env, clear=True)
        p.start()
        self.addCleanup(p.stop)


@contextmanager
def http_server(routes):
    """
    Start an HTTP server.

    :param routes: dictionary of responses by "[METHOD] [path]", as a body (str, bytes or JSON object), a tuple (status,
                    body[, headers]) or a function returning one of these given the request
    :yield:        base URL, list of the received requests (dictionaries)
    """
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def _handle(self):
            path, _, query = self.path.partition("?")
            body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
            r = {'method': self.command, 'url': self.path, 'path': path, 'query': query, 'headers': self.headers,
                 'body': body}
            requests.append(r)
            resp = routes.get("%s %s" % (self.command, path), (404, ""))
            resp = resp(r) if callable(resp) else resp
            status, body, headers = (resp + ({}, ))[:3] if isinstance(resp, tuple) else (200, resp, {})
            if not isinstance(body, (str, bytes)):
                body, headers = json.dumps(body), dict({'Content-Type': "application/json"}, **headers)
            body = body.encode() if isinstance(body, str) else body
            self.send_response(status)
            for k, v in dict({'Content-Type': "text/html"}, **headers).items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        do_DELETE = do_GET = do_HEAD = do_POST = do_PUT = _handle

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .02}, daemon=True).start()
    try:
        yield "http://127.0.0.1:%d" % server.server_port, requests
    finally:
        server.shutdown()
        server.server_close()


def certificate(folder):
    """
    Create a self-signed certificate for 127.0.0.1.

    :param folder: destination folder
    :return:       path to the certificate, TLS context for a server
    """
    if shutil.which("openssl") is None:
        raise SkipTest("openssl is not installed")
    cert, key = os.path.join(folder, "cert.pem"), os.path.join(folder, "key.pem")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=127.0.0.1",
                    "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", key, "-out", cert], check=True,
                   capture_output=True)
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.load_cert_chain(cert, key)
    return cert, context


def recv_until(conn, end):
    """ Read from a socket up to the given bytes, leaving what follows (messages can arrive together) for the next read. """
    data = b""
    while not data.endswith(end):
        chunk = conn.recv(1)
        if chunk == b"":
            break
        data += chunk
    return data


def smtp_handler(log, context=None, implicit=False, extensions=b""):
    """
    Get the handler of an SMTP server that only accepts the credentials me@example.com / pw.

    :param log:        list to which the commands and the messages are added
    :param context:    TLS context for STARTTLS or implicit TLS
    :param implicit:   use TLS from the start
    :param extensions: additional lines for the answer to EHLO
    """
    def handler(conn):
        def talk(conn):
            f = conn.makefile('rb')
            send = lambda l: conn.sendall(l + b"\r\n")
            while True:
                line = f.readline().strip()
                log.append(line)
                verb = line[:4].upper()
                if verb == b"EHLO":
                    send(b"250-test\r\n" + extensions + b"250 HELP")
                elif verb == b"STAR":
                    send(b"220 go")
                    with context.wrap_socket(conn, server_side=True) as tls:
                        return talk(tls)
                elif verb == b"AUTH":
                    send(b"235 ok" if line.endswith(b"AG1lQGV4YW1wbGUuY29tAHB3") else b"535 bad credentials")
                elif verb == b"RCPT" and b"refused" in line:
                    send(b"550 unknown")
                elif verb == b"DATA":
                    send(b"354 go")
                    data = b""
                    while not data.endswith(b"\r\n.\r\n"):
                        data += f.readline()
                    log.append(data)
                    send(b"250 ok")
                elif verb in [b"QUIT", b""]:
                    send(b"221 bye")
                    return
                else:
                    send(b"250 ok")
        if implicit:
            with context.wrap_socket(conn, server_side=True) as tls:
                tls.sendall(b"220 test\r\n")
                talk(tls)
        else:
            conn.sendall(b"220 test\r\n")
            talk(conn)
    return handler


def socks_server(log):
    """ Get the handler of a SOCKS5 proxy that connects to 127.0.0.1, whatever the requested host. """
    def handler(conn):
        conn.recv(1024)
        conn.sendall(b"\x05\x00")
        request = conn.recv(1024)
        host, port = request[5:5+request[4]].decode(), int.from_bytes(request[-2:], "big")
        log.append((host, port))
        with socket.create_connection(("127.0.0.1", port)) as remote:
            conn.sendall(b"\x05\x00\x00\x01" + b"\x00" * 6)

            def copy(src, dst):
                try:
                    while True:
                        data = src.recv(4096)
                        if data == b"":
                            break
                        dst.sendall(data)
                    dst.shutdown(socket.SHUT_WR)
                except OSError:
                    pass
            t = threading.Thread(target=copy, args=(remote, conn), daemon=True)
            t.start()
            copy(conn, remote)
            t.join(5)
    return handler


@contextmanager
def tcp_server(handler):
    """
    Start a TCP server handling each connection with the given function.

    :param handler: function taking the socket of the connection
    :yield:         port number
    """
    server = socket.create_server(("127.0.0.1", 0))

    def handle(conn):
        with conn:
            conn.settimeout(5)
            try:
                handler(conn)
                # closing a socket with unread data resets the connection, which can discard what was just sent
                conn.setblocking(False)
                while conn.recv(1024) != b"":
                    pass
            except OSError:  # including when there is nothing left to be read
                pass

    def serve():
        while True:
            try:
                conn, _ = server.accept()
            except OSError:
                return
            threading.Thread(target=handle, args=(conn, ), daemon=True).start()
    threading.Thread(target=serve, daemon=True).start()
    try:
        yield server.getsockname()[1]
    finally:
        try:
            server.shutdown(socket.SHUT_RDWR)  # wake up the blocked accept()
        except OSError:
            pass
        server.close()


@contextmanager
def in_tmp_dir():
    """ Run the block in a temporary directory. """
    cwd = os.getcwd()
    with TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            yield tmp
        finally:
            os.chdir(cwd)
