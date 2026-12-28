# -*- coding: UTF-8 -*-
"""Bot client for IRC sessions.

This bot allows to manage Internet Chat Relay discussion.

"""
from ..ssocket import SocketBot


__all__ = __features__ = ["IRCBot"]


class IRCBot(SocketBot):
    """
    Internet Relay Chat bot.

    :param host:     hostname or IP address
    :param port:     port number
    :param channel:  IRC channel
    :param nickname: bot's nickname
    :param fullname: bot's fullname
    :param disp:     display all exchanged messages or not
    :param verbose:  verbose mode or not
    :param prefix:   prefix messages for display or not
    :param no_proxy: force ignoring the proxy

    Example usage:

      from pybots import IRCBot

      with IRCBot('127.0.0.1', channel="test") as bot:
          bot.msg("world", "Hello !")
    """
    def __init__(self, host, port=6667, channel=None, nickname="ircbot", fullname="IRC Bot", *args, **kwargs):
        super(IRCBot, self).__init__(host, port, *args, **kwargs)
        self.__line = ""  # incomplete line from the last received data
        if channel and not channel.startswith("#"):
            channel = "#" + channel
        self.channel = channel
        self.nickname = nickname
        self.fullname = fullname
        self.connect()
        self.write("NICK {}".format(nickname))
        self.write("USER {} * * :{}".format(nickname, fullname))
        self.msg("nickserv", "iNOOPE")
        self.join(channel)

    def _receive(self, length=1024, disp=None):
        """
        Read data off the socket, answer to the PING messages (otherwise, the server ends the session) and check for
         errors.

        :param length: length of data to be read
        :param disp:   display the received data
        """
        data = super(IRCBot, self)._receive(length, disp)
        lines = (self.__line + data).split("\n")
        self.__line = lines.pop()
        for line in map(lambda l: l.rstrip("\r"), lines):
            if line.startswith("PING "):
                self.write("PONG {}".format(line[5:]), eol="\r\n")
            elif line.startswith("ERROR"):
                self.logger.error(line)
                super(IRCBot, self).close()
        return data

    def close(self):
        """
        Close the IRC session.
        """
        if self.socket is not None:
            try:
                self.socket.sendall(b"QUIT :End of session\r\n")
            except OSError:  # connection already closed by the server
                pass
        super(IRCBot, self).close()

    def join(self, channel=None):
        """
        Join an IRC channel (if any provided).
        """
        channel = channel or self.channel
        if channel is not None:
            if not channel.startswith("#"):
                channel = "#" + channel
            self.logger.debug("Joining channel {}...".format(channel))
            self.channel = channel
            self.write("JOIN {}".format(channel))
            self.buffer += self._receive()
            if "PING " in self.buffer:  # the server waits for the answer to its PING before going further
                self.buffer += self._receive()

    def msg(self, dest, msg):
        """
        Method for sending private messages.
        """
        self.write("PRIVMSG {} :{}".format(dest, msg), eol="\r\n")
