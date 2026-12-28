# -*- coding: UTF-8 -*-
"""Mixin for sending an email.

This mixin allows to add a sendmail functionality to a Bot, available through a 'send_mail()' method.

"""
from tinyscript.helpers.decorators import *
from tinyscript.helpers.notify import SECURITY, SERVERS

from ..protocols.smtp import SMTPBot
from ..ssocket import SocketBot
from ..web import WebBot


__all__ = ["SendMailMixin"]


@applicable_to(SocketBot, WebBot)
class SendMailMixin(object):
    @try_and_warn("Mail sending failed", trace=True)
    def send_mail(self, body, *attachments, **kwargs):
        """
        Send an email, using SMTPBot.

        :param body:        message body (HTML format)
        :param attachments: paths to the files to be attached
        :param from:        sender's email address
        :param to:          recipient's email address, or a list of these
        :param subject:     subject (default: name of the class of the bot)
        :param mailserver:  hostname or (hostname, port) of the server (default: the one of the sender's email provider,
                             if it is known)
        :param security:    unencrypted|starttls|ssl (default: according to the port)
        :param auth:        (username, password), or only the password if the username is the sender's email address
        :return:            list of the recipients accepted by the server, or None if the sending failed
        """
        option = lambda name, default=None: self._get_option('mailer', name, default, kwargs)
        sender, to, server, auth = option('from'), option('to'), option('mailserver'), option('auth')
        if not sender or not to:
            raise ValueError("Missing sender or recipient")
        server = server or SERVERS.get(sender.split("@")[-1])
        if server is None:
            raise ValueError("Missing mail server")
        host, port = (server, None) if isinstance(server, str) else server
        security = option('security') or SECURITY.get(port)
        if isinstance(auth, str):
            auth = (sender, auth)
        try:
            with SMTPBot(host, port, None if security == "unencrypted" else security, auth,
                         no_proxy=not self.config.get('proxies')) as bot:
                return bot.sendmail(to, option('subject', self.__class__.__name__), body, *attachments, sender=sender,
                                    html=True)
        except SystemExit:  # this must not stop the current bot
            raise ConnectionError("Cannot connect to the mail server")
