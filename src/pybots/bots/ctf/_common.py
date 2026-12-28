# -*- coding: UTF-8 -*-
"""Common functions for the CTF bots.

"""
import re


__all__ = ["session_cookie"]

COOKIE_FILE = ".cookie"


def session_cookie(cookie=None):
    """
    Validate and format a PHP session cookie.

    :param cookie: PHP session ID, as "PHPSESSID=..." or simply "..." ; if None, it is read from the .cookie file
    :return:       cookie formatted as "PHPSESSID=..."
    """
    if cookie is None:
        with open(COOKIE_FILE) as f:
            cookie = f.read()
    cookie = cookie.strip()
    if cookie.startswith("PHPSESSID="):
        cookie = cookie[len("PHPSESSID="):]
    # see session.sid_length and session.sid_bits_per_character in the documentation of PHP
    if not re.match(r"^[a-zA-Z0-9,-]{22,256}$", cookie):
        raise ValueError("Bad session cookie")
    return "PHPSESSID={}".format(cookie)
