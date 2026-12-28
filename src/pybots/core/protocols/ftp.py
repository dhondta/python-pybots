# -*- coding: UTF-8 -*-
"""Bot client for FTP sessions.

"""
import ftplib
import io
import os
import posixpath
from tinyscript.helpers.decorators import *

from ..ssocket import RemoteBot, ssl_context


__all__ = __features__ = ["FTPBot"]


class _FTP(ftplib.FTP):
    """ FTP client opening its connections with the given bot, that is, through its proxy if any. """
    bot = None

    def connect(self, host, port, timeout):
        self.host, self.port, self.timeout = host, port, timeout
        self.sock = self.bot._open_connection(host, port, timeout)
        self.af = self.sock.family
        self.file = self.sock.makefile('r', encoding=self.encoding)
        self.welcome = self.getresp()
        return self.welcome

    def makepasv(self):
        host, port = super(_FTP, self).makepasv()
        # ftplib uses the address of the peer, which is the one of the proxy
        return self.host if self.bot._use_proxy(self.host) else host, port

    def ntransfercmd(self, cmd, rest=None):
        # same as the parent for the passive mode, which is the only one that works through a proxy
        conn = self.bot._open_connection(*self.makepasv(), self.timeout)
        try:
            if rest is not None:
                self.sendcmd("REST %s" % rest)
            resp = self.sendcmd(cmd)
            if resp[0] == '2':
                resp = self.getresp()
            if resp[0] != '1':
                raise ftplib.error_reply(resp)
        except Exception:
            conn.close()
            raise
        return conn, ftplib.parse150(resp) if resp[:3] == '150' else None


class _FTPS(ftplib.FTP_TLS, _FTP):
    """ FTP client over TLS. """
    def ntransfercmd(self, cmd, rest=None):
        conn, size = _FTP.ntransfercmd(self, cmd, rest)
        if self._prot_p:
            # contrary to ftplib, reuse the TLS session as many servers require it
            conn = self.context.wrap_socket(conn, server_hostname=self.host, session=self.sock.session)
        return conn, size


class FTPBot(RemoteBot):
    """
    Bot for exchanging files with an FTP server, in passive mode.

    :param host:     hostname or IP address
    :param port:     port number
    :param username: username
    :param password: password
    :param tls:      encrypt the session (explicit FTPS)
    :param timeout:  timeout in seconds
    :param verify:   verify the certificate of the server ; this can also be the path to the CA certificates to be trusted
    :param encoding: encoding of the file names
    :param verbose:  verbose mode or not
    :param no_proxy: force ignoring the proxy

    Example usage:

      from pybots import FTPBot

      with FTPBot("ftp.example.com") as ftp:
          print(ftp.list("/pub"))
          ftp.download("/pub/README")
    """
    def __init__(self, host, port=21, username="anonymous", password="", tls=False, timeout=30, verify=True,
                 encoding="utf-8", verbose=False, no_proxy=False):
        self.ftp = None
        super(FTPBot, self).__init__(verbose, no_proxy)
        self.host, self.port, self.tls, self.timeout, self.verify = host, port, tls, timeout, verify
        self.encoding, self.__auth = encoding, (username, password)
        self.connect()

    def __transfer(self, path, destination):
        """
        Retrieve a file into a file object.
        """
        self.logger.debug("Retrieving {}...".format(path))
        self._session.retrbinary("RETR " + path, destination.write, 65536)

    @property
    def _session(self):
        if self.ftp is None:
            raise ftplib.error_temp("Not connected")
        return self.ftp

    def close(self):
        """
        Close the session.
        """
        if self.ftp is not None:
            try:
                self.ftp.quit()
            except ftplib.all_errors:  # already closed by the server
                self.ftp.close()
        self.ftp = None

    @try_or_die("FTP connection failed", ftplib.all_errors)
    def connect(self):
        """
        Connect to the server and log in.
        """
        self.close()
        self.logger.debug("Connecting to {}:{}...".format(self.host, self.port))
        ftp = _FTPS(context=ssl_context(self.verify), encoding=self.encoding) if self.tls else _FTP(encoding=self.encoding)
        ftp.bot = self
        try:
            ftp.connect(self.host, self.port, self.timeout)
            ftp.login(*self.__auth)  # with TLS, the session is encrypted before sending the credentials
            if self.tls:
                ftp.prot_p()  # also encrypt the data
        except ftplib.all_errors:
            ftp.close()
            raise
        self.ftp = ftp
        self.logger.debug(ftp.welcome)

    @try_and_warn("Command failed", ftplib.all_errors, trace=True)
    def command(self, command):
        """
        Send a raw command (that does not transfer data), e.g. "SITE HELP".

        :param command: command line
        :return:        response of the server, or None if it is an error
        """
        return self._session.sendcmd(command)

    @try_and_warn("Directory change failed", ftplib.all_errors, trace=True)
    def cwd(self, path):
        """
        Change the current directory.

        :param path: path to the new directory
        :return:     path to the current directory, or None if this failed
        """
        self._session.cwd(path)
        return self._session.pwd()

    @try_and_warn("Deletion failed", ftplib.all_errors, trace=True)
    def delete(self, path):
        """
        Delete a file.

        :param path: path to the remote file
        :return:     path to the deleted file, or None if this failed
        """
        self._session.delete(path)
        return path

    @try_and_warn("Download failed", ftplib.all_errors, trace=True)
    def download(self, path, filename=None):
        """
        Download a file.

        :param path:     path to the remote file
        :param filename: destination filename (default: name of the remote file, in the current directory)
        :return:         destination filename, or None if the download failed
        """
        filename = filename or posixpath.basename(path)
        # do not alter an existing file if the download fails
        part = filename + ".part"
        with open(part, 'xb') as f:
            try:
                self.__transfer(path, f)
            except BaseException:
                f.close()
                os.remove(part)
                raise
        os.replace(part, filename)
        return filename

    @try_and_warn("Download failed", ftplib.all_errors, trace=True)
    def get(self, path):
        """
        Get the content of a file.

        :param path: path to the remote file
        :return:     content (bytes), or None if the download failed
        """
        content = io.BytesIO()
        self.__transfer(path, content)
        return content.getvalue()

    @try_and_warn("Listing failed", ftplib.all_errors, trace=True)
    def list(self, path=""):
        """
        List the names of the files in a directory.

        :param path: path to the directory (default: current one)
        :return:     list of names, or None if the listing failed
        """
        try:
            names = self._session.nlst(*([path] if path else []))
        except ftplib.error_perm as e:
            if "no files" in str(e).lower():  # answer of some servers for an empty directory
                return []
            raise
        # depending on the server, the names can include the path
        return [n for n in map(posixpath.basename, names) if n not in ["", ".", ".."]]

    @try_and_warn("Upload failed", ftplib.all_errors, trace=True)
    def upload(self, filename, path=None):
        """
        Upload a file.

        :param filename: path to the local file
        :param path:     path to the remote file (default: name of the local file, in the current directory)
        :return:         path to the remote file, or None if the upload failed
        """
        path = path or os.path.basename(filename)
        with open(filename, 'rb') as f:
            self.logger.debug("Sending {}...".format(path))
            self._session.storbinary("STOR " + path, f, 65536)
        return path
