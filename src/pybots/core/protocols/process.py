# -*- coding: UTF-8 -*-
"""Bot client for local processes.

This bot allows to interact with a program through its standard input and output by using simple read/write methods.

"""
import os
import shlex
import socket
import subprocess
from select import select
from tinyscript.helpers.decorators import *

from ..ssocket import SocketBot


__all__ = __features__ = ["ProcessBot"]


class Pipes(object):
    """
    Minimal socket-like interface for the standard input and output of a process.

    :param command: list of arguments
    :param timeout: timeout for reading and writing (None means no timeout)
    :param kwargs:  subprocess.Popen keyword-arguments
    """
    def __init__(self, command, timeout=None, **kwargs):
        kwargs.setdefault('stderr', subprocess.STDOUT)
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0, **kwargs)
        self.stdin, self.stdout, self.timeout, self.data = self.process.stdin, self.process.stdout, timeout, b""
        os.set_blocking(self.stdin.fileno(), False)

    def close(self, delay=1):
        """ Close the pipes and stop the process if it does not end by itself. """
        self.shutdown()
        for stop in [lambda: None, self.process.terminate, self.process.kill]:
            stop()
            try:
                self.process.wait(delay)
                break
            except subprocess.TimeoutExpired:
                continue
        self.stdout.close()

    def recv(self, length):
        """ Read the output of the process, waiting for some if required. """
        if self.data == b"":
            if not select([self.stdout], [], [], self.timeout)[0]:
                raise socket.timeout("timed out")
            return os.read(self.stdout.fileno(), length)
        data, self.data = self.data[:length], self.data[length:]
        return data

    def sendall(self, data):
        """ Write to the input of the process ; its output is collected meanwhile, as it could otherwise be blocked. """
        if self.stdin.closed:
            raise BrokenPipeError("The input of the process is closed")
        data, outputs = memoryview(data), [self.stdout]
        while len(data) > 0:
            readable, writable, _ = select(outputs, [self.stdin], [], self.timeout)
            if not readable and not writable:
                raise socket.timeout("timed out")
            if readable:
                chunk = os.read(self.stdout.fileno(), 65536)
                self.data += chunk
                if chunk == b"":  # output closed by the process
                    outputs = []
            if writable:
                data = data[self.stdin.write(data) or 0:]

    def shutdown(self):
        """ Close the input of the process. """
        self.stdin.close()


class ProcessBot(SocketBot):
    """
    Bot for interacting with a local process. It has the same interface as the TCP one.

    NB: This is not supported on Windows. Many programs do not write their output immediately when it is not a terminal ;
         this can often be changed, e.g. with "python -u" or "stdbuf -oL [command]".

    :param command: command line, as a string or a list of arguments ; it is NOT interpreted by a shell
    :param disp:    display all exchanged messages or not
    :param verbose: verbose mode or not
    :param prefix:  prefix messages for display or not
    :param timeout: time to wait for some output, in seconds (0 means no timeout)
    :param kwargs:  subprocess.Popen keyword-arguments, e.g. 'cwd' or 'env'

    Example usage:

      from pybots import ProcessBot

      with ProcessBot("bc -q") as bc:
          print(bc.send_receive("6 * 7"))
    """
    prefix_srv = "[PRC]"
    close_on_timeout = False

    def __init__(self, command, disp=False, verbose=False, prefix=False, timeout=0, **kwargs):
        self.command = shlex.split(command) if isinstance(command, str) else [os.fspath(x) for x in command]
        self.process = None
        self.__kwargs = kwargs
        super(ProcessBot, self).__init__(None, None, disp, verbose, prefix, no_proxy=True)
        self.connect(timeout)

    @try_or_die("Process execution failed", OSError)
    def connect(self, timeout=0):
        """
        Start the process, after having stopped the previous one if any.

        :param timeout: time to wait for some output, in seconds (0 means no timeout)
        """
        self.close()
        self._reset_decoder()
        self.logger.debug("Starting '{}'...".format(shlex.join(self.command)))
        self.socket = Pipes(self.command, timeout if timeout > 0 else None, **self.__kwargs)
        self.process = self.socket.process

    @property
    def returncode(self):
        """ Exit code of the process, or None if it is still running. """
        return None if self.process is None else self.process.poll()

    def send_eof(self):
        """
        Close the input of the process, for those that wait for its end. The output can still be read.
        """
        if self.socket is not None:
            self.socket.shutdown()
