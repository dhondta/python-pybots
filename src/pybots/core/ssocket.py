# -*- coding: UTF-8 -*-
"""Bot client for socket communication.

This generic bot allows to manage a socket session by using simple read/write
 methods.

"""
import base64
import codecs
import ipaddress
import re
import socket
from tinyscript.helpers.decorators import *
from urllib.parse import unquote, urlparse
from urllib.request import proxy_bypass

from .template import Template


__all__ = ["SocketBot"]


class ProxyError(socket.error):
    """ Error raised when a connection cannot be established through a proxy. """


def _recv_exactly(sock, length):
    """
    Read exactly the given number of bytes.

    :param sock:   socket instance
    :param length: number of bytes to be read
    """
    data = b""
    while len(data) < length:
        chunk = sock.recv(length - len(data))
        if chunk == b"":
            raise ProxyError("Connection closed by the proxy")
        data += chunk
    return data


def _http_tunnel(sock, host, port, user, password):
    """ Open a tunnel to the given host and port with the CONNECT method of HTTP. """
    target = "{}:{}".format("[%s]" % host if ":" in host else host, port)
    request = "CONNECT {0} HTTP/1.1\r\nHost: {0}\r\n".format(target)
    if user:
        creds = base64.b64encode("{}:{}".format(user, password or "").encode('utf-8')).decode()
        request += "Proxy-Authorization: Basic {}\r\n".format(creds)
    sock.sendall((request + "\r\n").encode('utf-8'))
    # read byte per byte up to the end of the headers, in order not to consume data from the target host
    response = b""
    while not response.endswith(b"\r\n\r\n"):
        if len(response) > 65536:
            raise ProxyError("Bad response from the proxy")
        response += _recv_exactly(sock, 1)
    status = response.split(b"\r\n", 1)[0].decode('utf-8', "replace")
    try:
        code = int(status.split()[1])
    except (IndexError, ValueError):
        raise ProxyError("Bad response from the proxy: {}".format(status))
    if not 200 <= code < 300:
        raise ProxyError("Proxy server returned error: {}".format(status))


def _socks4_tunnel(sock, host, port, user, password):
    """ Open a tunnel to the given host and port with SOCKS4 (or SOCKS4a if the host is a name). """
    try:
        ip, name = ipaddress.IPv4Address(host).packed, b""
    except ValueError:
        ip, name = b"\x00\x00\x00\x01", host.encode('idna') + b"\x00"
    sock.sendall(b"\x04\x01" + port.to_bytes(2, "big") + ip + (user or "").encode('utf-8') + b"\x00" + name)
    code = _recv_exactly(sock, 8)[1]
    if code != 0x5a:
        raise ProxyError("SOCKS4 proxy returned error: 0x{:02x}".format(code))


def _socks5_tunnel(sock, host, port, user, password):
    """ Open a tunnel to the given host and port with SOCKS5 (see RFC 1928 and 1929). """
    sock.sendall(b"\x05\x02\x00\x02" if user else b"\x05\x01\x00")
    method = _recv_exactly(sock, 2)[1]
    if method == 2 and user:
        u, p = user.encode('utf-8'), (password or "").encode('utf-8')
        sock.sendall(b"\x01" + bytes([len(u)]) + u + bytes([len(p)]) + p)
        if _recv_exactly(sock, 2)[1] != 0:
            raise ProxyError("SOCKS5 proxy authentication failed")
    elif method != 0:
        raise ProxyError("SOCKS5 proxy does not support the available authentication methods")
    try:
        ip = ipaddress.ip_address(host)
        addr = (b"\x01" if ip.version == 4 else b"\x04") + ip.packed
    except ValueError:
        name = host.encode('idna')
        addr = b"\x03" + bytes([len(name)]) + name
    sock.sendall(b"\x05\x01\x00" + addr + port.to_bytes(2, "big"))
    _, code, _, atype = _recv_exactly(sock, 4)
    if code != 0:
        raise ProxyError("SOCKS5 proxy returned error: 0x{:02x}".format(code))
    # consume the bound address and port
    _recv_exactly(sock, {1: 4, 4: 16}.get(atype) or _recv_exactly(sock, 1)[0])
    _recv_exactly(sock, 2)


TUNNELS = {
    'http':    _http_tunnel,
    'socks':   _socks5_tunnel,
    'socks4':  _socks4_tunnel,
    'socks4a': _socks4_tunnel,
    'socks5':  _socks5_tunnel,
    'socks5h': _socks5_tunnel,
}


class SocketBot(Template):
    """
    Generic socket bot.
    
    Inspired from implementation available at:
     https://gist.github.com/leonjza/f35a7252babdf77c8421

    :param host:     hostname or IP address
    :param port:     port number
    :param disp:     display all exchanged messages or not
    :param verbose:  verbose mode or not
    :param prefix:   prefix messages for display or not
    :param no_proxy: force ignoring the proxy
    """
    prefix_srv = "[SRV]"
    prefix_bot = "[BOT]"

    def __init__(self, host, port, disp=False, verbose=False, prefix=False, no_proxy=False):
        super(SocketBot, self).__init__(verbose, no_proxy)
        self.socket = None
        self.buffer = ""
        self.disp = disp
        self.host = host
        self.port = port
        self.prefix = prefix
        self._set_proxy()
        self._reset_decoder()

    def _open(self, timeout=None):
        """
        Open a socket to the remote host, through the proxy if any.

        :param timeout: socket timeout
        """
        if self._proxy is None or proxy_bypass(self.host):
            return socket.create_connection((self.host, self.port), timeout)
        self.logger.debug("Connecting through the proxy ({}:{})...".format(self._proxy.hostname, self._proxy.port))
        s = socket.create_connection((self._proxy.hostname, self._proxy.port), timeout)
        try:
            user, password = [None if x is None else unquote(x) for x in (self._proxy.username, self._proxy.password)]
            TUNNELS[self._proxy.scheme](s, self.host, int(self.port), user, password)
        except Exception:
            s.close()
            raise
        return s

    def _receive(self, length=1024, disp=None):
        """
        Read data off the socket, keeping it as is (that is, including the end of lines).

        :param length: length of data to be read
        :param disp:   display the received data
        """
        self.logger.debug("Reading block of {}B...".format(length))
        data = ""
        try:
            raw = self.socket.recv(length)
            # the decoder keeps the incomplete multi-byte characters for the next read
            data = self._decoder.decode(raw)
            self._eof = raw == b""
        except socket.error as e:
            self.logger.exception(str(e))
            self.close()
        except AttributeError:  # occurs when self.socket is closed
            pass
        self._eof |= self.socket is None
        if (self.disp if disp is None else disp) and len(data.strip()) > 0:
            print(self.__prefix_data(data, 'r'))
        return data

    def _reset_decoder(self):
        """
        Reset the state related to the received data, for use with a new connection.
        """
        self._decoder = codecs.getincrementaldecoder('utf-8')("replace")
        self._eof = False

    def __prefix_data(self, data, mode='r'):
        """
        Prefix data with bot/server mark if set through self.prefix.

        :param data: data to be prefixed
        :param mode: 'r' for read (from server), 'w' for write (from bot)
        :return:     data prefixed accordingly
        """
        if self.prefix:
            prefix = [self.prefix_bot, self.prefix_srv][mode == 'r']
            l = len(prefix)
            data = prefix + " " + "\n {0}".format(l * " ").join(data.split('\n'))
        return data.strip()

    def _set_proxy(self, **kwargs):
        """
        Set the proxy to be used for the next connection, if any.
        
        :param socks: proxy URL (only if this setting is to be overwritten) ; its scheme determines the protocol: socks4,
                       socks5 or http (that is, using the CONNECT method)
        """
        self._proxy = None
        prx = self._get_option('proxies', 'socks', None, kwargs)
        if not prx:
            return
        proxy = urlparse(prx if "://" in prx else "socks5://" + prx)
        if proxy.scheme not in TUNNELS:
            raise ValueError("Bad proxy scheme '{}' (should be one of: {})".format(proxy.scheme, "|".join(TUNNELS)))
        if not proxy.hostname or not proxy.port:
            raise ValueError("Bad proxy (missing host or port)")
        self._proxy = proxy

    def close(self):
        """
        Close the eventually opened socket.
        """
        try:
            self.socket.close()
        except AttributeError:  # already closed
            pass
        self.socket = None

    @try_or_die("Socket establishment failed", socket.error)
    def connect(self, host=None, port=None, timeout=0, blocking=True):
        """
        Create a socket and connect to the input host.

        :param host:     server hostname
        :param port:     port number
        :param timeout:  socket timeout in seconds (0 means no timeout) ; it applies to the connection and to the
                          next operations
        :param blocking: set blocking socket ; if False, the timeout only applies to the connection
        """
        self.logger.debug("Connecting to the remote host...")
        restart = self.socket is not None
        if host:  # new host was input through connect()
            self.host, restart = host, True
        if port:  # new port was input through connect()
            self.port, restart = port, True
        if self.host and self.port:
            if restart:  # close and dispose the old socket
                self.close()
            self._reset_decoder()
            self.socket = self._open(timeout if timeout > 0 else None)
            self.logger.debug("Connected to {}:{}".format(self.host, self.port))
            if not blocking:
                self.socket.setblocking(False)
        else:
            self.logger.error("Missing parameter (host and/or port)")

    @try_or_die("Read failed")
    def read(self, length=1024, disp=None):
        """
        Read a given length of bytes off the socket.

        :param length: length of data to be read
        :param disp:   display the received data
        """
        return self._receive(length, disp).rstrip("\r\n")
 
    def read_until(self, pattern, disp=None, limit=10):
        """
        Read data into the buffer up to a given data.

        :param pattern: input pattern until which the data must be read
                        3 types are allowed:
                        - string
                        - list of strings
                        - compiled regex object (re.compile(...))
        :param disp:    display the received data
        :param limit:   maximum number of iterations in while loops
        """
        self.logger.debug("Reading until one of the given patterns...")
        if isinstance(pattern, bytes):
            pattern = pattern.decode('utf-8')
        if isinstance(pattern, str):
            pattern = [pattern]
        if isinstance(pattern, (list, tuple)):
            def end():
                for p in pattern:
                    if p in self.buffer:
                        return self.buffer.index(p) + len(p)
        elif isinstance(pattern, re.Pattern):
            def end():
                m = pattern.search(self.buffer)
                if m is not None:
                    return m.end()
        else:
            self.logger.error("Incorrect pattern")
            return
        i = 0
        while end() is None:
            if i >= limit or self._eof:
                self.logger.debug("No pattern found")
                return ""
            self.buffer += self._receive(disp=disp)
            i += 1
        pos = end()
        data, self.buffer = self.buffer[:pos], self.buffer[pos:]
        self.logger.debug("Read until pattern")
        return data
  
    def receive(self, *args, **kwargs):
        """
        Alias for read and read_until.
        """
        r = isinstance(args[0], int) if len(args) > 0 else 'pattern' not in kwargs.keys()
        return [self.read_until, self.read][r](*args, **kwargs)

    def send_receive(self, data='', pattern='\n', eol='\n', disp=None, sanitize=lambda x: x):
        """
        Write input data to the socket and directly read until a given pattern.

        :param data:     input data to be sent
        :param pattern:  input pattern until which the data must be read
        :param eol:      end of line characters
        :param disp:     display the sent data
        :param sanitize: sanitization function, e.g. for avoiding leaking a password in the debug information
        """
        self.write(data, eol, disp, sanitize)
        return self.read_until(pattern, disp)

    @try_or_die("Write failed")
    def write(self, data='', eol='\n', disp=None, sanitize=lambda x: x):
        """
        Write input data to the socket.

        :param data:     input data to be sent
        :param eol:      end of line characters
        :param disp:     display the sent data
        :param sanitize: sanitization function, e.g. for avoiding leaking a password in the debug information
        """
        raw = data if isinstance(data, bytes) else data.encode('utf-8')
        data = raw.decode('utf-8', "replace")
        d = sanitize(data)
        self.logger.debug("Writing '{}' to the socket...".format(d[:7] + "..." if len(d) > 10 else d))
        try:
            self.socket.sendall(raw + (eol if isinstance(eol, bytes) else eol.encode('utf-8')))
        except socket.error as e:
            self.logger.exception(e)
            self.close()
            return ""
        except AttributeError:  # occurs when self.socket is closed
            return ""
        except Exception as e:       # for any other exception, display it
            self.logger.exception(e)
            self.logger.warning("Returned empty buffer")
            return ""
        if [disp, self.disp][disp is None]:
            print(self.__prefix_data(data, 'w'))
        return data
    send = write

