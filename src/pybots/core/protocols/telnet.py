# -*- coding: UTF-8 -*-
"""Bot client for Telnet sessions.

This bot handles the control sequences of the Telnet protocol, so that only the text of the session is read.

"""
import re

from ..ssocket import SocketBot


__all__ = __features__ = ["TelnetBot"]

# see RFC 854
SE, SB, WILL, WONT, DO, DONT, IAC = 240, 250, 251, 252, 253, 254, 255
# options that the server is allowed to enable (as it handles the echo and does not wait for a "go ahead")
ECHO, SGA = 1, 3
MAX_PENDING = 65536


class TelnetBot(SocketBot):
    """
    Telnet bot.

    NB: Telnet is not encrypted, including the credentials.

    :param host:    hostname or IP address
    :param port:    port number
    :param timeout: socket timeout in seconds (0 means no timeout)
    :param args:    SocketBot arguments
    :param kwargs:  SocketBot keyword-arguments

    Example usage:

      from pybots import TelnetBot

      with TelnetBot('192.168.1.1') as telnet:
          if telnet.login("admin", "password"):
              print(telnet.send_receive("uptime", "$ "))
    """
    eol = "\r\n"

    def __init__(self, host, port=23, *args, timeout=0, **kwargs):
        super(TelnetBot, self).__init__(host, port, *args, **kwargs)
        self.connect(timeout=timeout)

    def _filter(self, raw):
        """
        Remove the control sequences from the received data and refuse the options requested by the server, except those
         that are relevant for a simple client.

        :param raw: received bytes
        """
        data, text, i = self._pending + raw, bytearray(), 0
        while i < len(data):
            if data[i] != IAC:
                if data[i] != 0:  # no operation, e.g. in "\r\0"
                    text.append(data[i])
                i += 1
                continue
            command = data[i+1:i+2]
            if command == b"":  # incomplete sequence, to be continued with the next data
                break
            command = command[0]
            if command == IAC:  # escaped byte
                text.append(IAC)
                i += 2
            elif command in [WILL, WONT, DO, DONT]:
                if i + 2 >= len(data):
                    break
                self.__negotiate(command, data[i+2])
                i += 3
            elif command == SB:  # parameters of an option, up to the first IAC SE (while IAC IAC is an escaped byte)
                end = re.compile(b"(?:[^\xff]|\xff[^\xf0])*?\xff\xf0", re.S).match(data, i + 2)
                if end is None:
                    break
                i = end.end()
            else:
                i += 2
        self._pending = data[i:]
        if len(self._pending) > MAX_PENDING:
            raise OSError("Bad Telnet sequence")
        return bytes(text)

    def _receive(self, length=None, disp=None):
        """
        Read data off the socket until there is some text.

        :param length: length of data to be read
        :param disp:   display the received data
        """
        while True:
            data = super(TelnetBot, self)._receive(length, disp)
            if data != "" or self._eof:
                return data

    def _reset_decoder(self):
        """
        Reset the state related to the received data, for use with a new connection.
        """
        super(TelnetBot, self)._reset_decoder()
        self._pending, self.__answered = b"", set()

    def __negotiate(self, command, option):
        """
        Answer to a request of the server about an option.

        :param command: DO|DONT|WILL|WONT
        :param option:  code of the option
        """
        # answer only once, in order to avoid negotiation loops
        if command in [WONT, DONT] or (command, option) in self.__answered:
            return
        self.__answered.add((command, option))
        answer = WONT if command == DO else DO if option in [ECHO, SGA] else DONT
        self.socket.sendall(bytes([IAC, answer, option]))

    def login(self, username, password, prompt=r"[$#>%]\s*$", limit=100):
        """
        Log in with the given credentials.

        :param username: username
        :param password: password
        :param prompt:   regular expression matching the prompt that is displayed once logged in
        :param limit:    maximum number of blocks to be read for each step
        :return:         whether the login succeeded
        """
        user = re.compile(r"(?:login|user(?:\s*name)?)\s*:\s*$", re.I)
        if self.read_until(user, limit=limit) == "":
            return False
        self.write(username)
        if self.read_until(re.compile(r"password[^:\n]*:\s*$", re.I), limit=limit) == "":
            return False
        self.write(password, disp=False, sanitize=lambda x: "***")
        # either the shell is available or the login failed and is started again
        success, failure = re.compile(prompt), r"incorrect|invalid|fail|denied|" + user.pattern
        text = self.read_until(re.compile("(?:%s)|(?i:%s)" % (prompt, failure)), limit=limit)
        return text != "" and success.search(text) is not None and re.search(failure, text, re.I) is None

    def write(self, data='', *args, **kwargs):
        """
        Write input data to the socket (see SocketBot.write).

        :param data: input data to be sent
        """
        if isinstance(data, bytes):
            data = data.replace(bytes([IAC]), bytes([IAC, IAC]))
        return super(TelnetBot, self).write(data, *args, **kwargs)
