"""Specific-purpose bots.

This package provides specific-purpose bot implementations for managing sessions
 with remote hosts in an automated way according to specific protocols.

"""
from .ftp import *
from .http import *
from .irc import *
from .process import *
from .smtp import *
from .tcp import *
from .telnet import *
from .udp import *

from .ftp import __features__ as _ftp
from .http import __features__ as _http
from .irc import __features__ as _irc
from .process import __features__ as _process
from .smtp import __features__ as _smtp
from .tcp import __features__ as _tcp
from .telnet import __features__ as _telnet
from .udp import __features__ as _udp


__all__ = __features__ = _ftp + _http + _irc + _process + _smtp + _tcp + _telnet + _udp
