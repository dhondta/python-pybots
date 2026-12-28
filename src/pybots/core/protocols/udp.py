# -*- coding: UTF-8 -*-
"""Bot client for UDP exchanges.

This bot allows to exchange datagrams by using simple read/write methods.

"""
import socket

from ..ssocket import ProxyError, SocketBot


__all__ = __features__ = ["UDPBot"]


class UDPBot(SocketBot):
    """
    UDP bot. It has the same interface as the TCP one, but each write sends a single datagram and each read gets a
     single one. As datagrams can be lost, reading returns an empty string when nothing is received within the timeout.

    NB: The proxies do not support UDP. If one is configured, an error is raised instead of contacting the host directly ;
         use 'no_proxy=True' to allow this.

    :param host:    hostname or IP address
    :param port:    port number
    :param timeout: time to wait for a datagram, in seconds (0 means no timeout)
    :param args:    SocketBot arguments
    :param kwargs:  SocketBot keyword-arguments

    Example usage:

      from pybots import UDPBot

      with UDPBot('127.0.0.1', 9999) as udp:
          print(udp.send_receive("hello"))
    """
    # by default, read whole datagrams ; what exceeds the requested length is lost
    block_size = 65535
    close_on_timeout = False

    def __init__(self, host, port, *args, timeout=5, **kwargs):
        super(UDPBot, self).__init__(host, port, *args, **kwargs)
        self.connect(timeout=timeout)

    def _open(self, timeout=None):
        """
        Create the socket ; "connecting" it only sets the remote host, so that the other ones are ignored.

        :param timeout: socket timeout
        """
        if self._use_proxy(self.host):
            raise ProxyError("UDP is not supported through a proxy ; use 'no_proxy=True' to contact the host directly")
        family, kind, proto, _, addr = socket.getaddrinfo(self.host, self.port, type=socket.SOCK_DGRAM)[0]
        s = socket.socket(family, kind, proto)
        try:
            s.settimeout(timeout)
            s.connect(addr)
        except OSError:
            s.close()
            raise
        return s

    def _receive(self, length=None, disp=None):
        """
        Receive a datagram.

        :param length: maximum length of data to be read
        :param disp:   display the received data
        """
        data = super(UDPBot, self)._receive(length, disp)
        self._eof = self.socket is None  # an empty datagram does not mean the end of the exchange
        return data
