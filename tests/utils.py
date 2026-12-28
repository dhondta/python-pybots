# -*- coding: UTF-8 -*-
"""Local servers and helpers for the tests ; nothing is requested from the Internet.

"""
import json
import os
import socket
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch


__all__ = ["http_server", "in_tmp_dir", "patch", "tcp_server", "BaseTestCase"]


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
            except OSError:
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
