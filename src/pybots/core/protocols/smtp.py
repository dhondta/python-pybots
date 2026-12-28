# -*- coding: UTF-8 -*-
"""Bot client for sending emails.

"""
import mimetypes
import os
import smtplib
from email.message import EmailMessage
from email.utils import formatdate, getaddresses, make_msgid
from tinyscript.helpers.decorators import *

from ..ssocket import RemoteBot, ssl_context


__all__ = __features__ = ["SMTPBot"]

PORTS = {None: 25, 'starttls': 587, 'ssl': 465}


class _SMTP(smtplib.SMTP):
    """ SMTP client opening its connection with the given function. """
    def __init__(self, opener, *args, **kwargs):
        self.__opener = opener
        super(_SMTP, self).__init__(*args, **kwargs)

    def _get_socket(self, host, port, timeout):
        return self.__opener(host, port, timeout)


class _SMTPS(smtplib.SMTP_SSL, _SMTP):
    """ SMTP client over TLS ; SMTP_SSL wraps the socket opened by _SMTP. """
    def __init__(self, opener, *args, **kwargs):
        self._SMTP__opener = opener
        smtplib.SMTP_SSL.__init__(self, *args, **kwargs)


class SMTPBot(RemoteBot):
    """
    Bot for sending emails with an SMTP server.

    :param host:     hostname or IP address
    :param port:     port number (default: 25, 587 with STARTTLS or 465 with SSL)
    :param security: None|"starttls"|"ssl"
    :param auth:     authentication credentials as a tuple
    :param timeout:  timeout in seconds
    :param verify:   verify the certificate of the server ; this can also be the path to the CA certificates to be trusted
    :param verbose:  verbose mode or not
    :param no_proxy: force ignoring the proxy

    Example usage:

      from pybots import SMTPBot

      with SMTPBot("smtp.example.com", security="starttls", auth=("me@example.com", "password")) as smtp:
          smtp.sendmail("you@example.com", "Subject", "Hello !", "report.pdf")
    """
    def __init__(self, host, port=None, security=None, auth=None, timeout=30, verify=True, verbose=False, no_proxy=False):
        if security not in PORTS:
            raise ValueError("Bad security (should be one of: None|starttls|ssl)")
        self.smtp = None
        super(SMTPBot, self).__init__(verbose, no_proxy)
        self.host, self.port, self.security = host, port or PORTS[security], security
        self.auth_info, self.timeout, self.verify = auth, timeout, verify
        self.connect()

    def close(self):
        """
        Close the session.
        """
        if self.smtp is not None:
            try:
                self.smtp.quit()
            except OSError:  # already closed by the server ; NB: smtplib.SMTPException inherits from OSError
                self.smtp.close()
        self.smtp = None

    @try_or_die("SMTP connection failed", OSError)
    def connect(self):
        """
        Connect to the server and log in if there are credentials.
        """
        self.close()
        self.logger.debug("Connecting to {}:{}...".format(self.host, self.port))
        if self.security == "ssl":
            self.smtp = _SMTPS(self._open_connection, self.host, self.port, timeout=self.timeout,
                               context=ssl_context(self.verify))
        else:
            self.smtp = _SMTP(self._open_connection, self.host, self.port, timeout=self.timeout)
            if self.security == "starttls":
                self.smtp.starttls(context=ssl_context(self.verify))
        if self.auth_info:
            if self.security is None:
                self.logger.warning("The credentials are sent unencrypted")
            self.smtp.login(*self.auth_info)

    @try_and_warn("Mail sending failed", OSError, trace=True)
    def sendmail(self, to, subject="", body="", *attachments, sender=None, cc=None, bcc=None, html=False):
        """
        Send an email.

        :param to:          recipient's email address, or a list of these
        :param subject:     subject
        :param body:        message body
        :param attachments: paths to the files to be attached
        :param sender:      sender's email address (default: username used for logging in, if it is an email address)
        :param cc:          recipient, or list of these, in copy
        :param bcc:         recipient, or list of these, in blind copy
        :param html:        whether the body is formatted in HTML
        :return:            list of the recipients accepted by the server, or None if the sending failed
        """
        sender = sender or (self.auth_info or ("", ))[0]
        if "@" not in sender:
            raise ValueError("Missing sender")
        fields = [[x] if isinstance(x, str) else list(x or []) for x in (to, cc, bcc)]
        recipients = [address for _, address in getaddresses(sum(fields, [])) if address != ""]
        if len(recipients) == 0:
            raise ValueError("Missing recipient")
        # NB: EmailMessage refuses the line feeds in the headers, thus preventing the injection of other ones
        msg = EmailMessage()
        msg['From'], msg['Subject'], msg['Date'] = sender, subject, formatdate(localtime=True)
        msg['Message-ID'] = make_msgid(domain=getaddresses([sender])[0][1].split("@")[-1])
        for name, addresses in zip(["To", "Cc"], fields):  # the blind copies must not appear in the message
            if len(addresses) > 0:
                msg[name] = ", ".join(addresses)
        msg.set_content(body, subtype="html" if html else "plain")
        for path in attachments:
            mimetype, encoding = mimetypes.guess_type(path)
            maintype, subtype = (mimetype if mimetype and not encoding else "application/octet-stream").split("/", 1)
            with open(path, 'rb') as f:
                msg.add_attachment(f.read(), maintype=maintype, subtype=subtype, filename=os.path.basename(path))
        if self.smtp is None:
            raise smtplib.SMTPServerDisconnected("Not connected")
        refused = self.smtp.send_message(msg, sender, recipients)
        for address, (code, message) in refused.items():
            self.logger.warning("Recipient {} refused: {} {}".format(address, code, message.decode('utf-8', "replace")))
        accepted = [r for r in recipients if r not in refused]
        self.logger.info("Mail sent to {}".format(", ".join(accepted)))
        return accepted
