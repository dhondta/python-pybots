# -*- coding: UTF-8 -*-
"""Bot client for HTTP session with response parsing.

The HTTPBot class, inheriting from the WebBot class holding the base mechanism and logging, manages Web interactions
 with the sites handling response parsing with BeautifulSoup. The JSONBot does the same, but handling a JSON request and
 response.

"""
import bs4
import simplejson
from tinyscript.helpers.decorators import *

from ..web import WebBot


__all__ = __features__ = ["HTTPBot", "JSONBot"]


class HTTPBot(WebBot):
    """
    HTTPBot class holding the machinery for building an HTTP client.

    :param url:      base URL to the challenge site
    :param auth:     authentication credentials as a tuple
    :param verbose:  debug level
    :param no_proxy: force ignoring the proxy

    Example usage:

      from pybots import HTTPBot

      with HTTPBot('http://127.0.0.1:8080') as bot:
          print(bot.get("/page.html").response.text)
          
    """
    soup = None
    
    def request(self, *args, **kwargs):
        """
        Get a Web page (see WebBot.request).
        """
        if not kwargs.get('stream'):
            self.soup = None  # if the request fails, do not keep the previous result
        return super(HTTPBot, self).request(*args, **kwargs)
    
    @try_and_warn("BeautifulSoup parsing failed")
    def parse(self):
        """
        Parse the requested Web page.
        """
        self.soup = None  # this ensures that the soup attribute is set
        # when the server does not tell the charset, let BeautifulSoup detect it (requests would assume ISO-8859-1)
        r = self.response
        page = r.text if "charset" in r.headers.get('Content-Type', "").lower() else r.content
        self.soup = bs4.BeautifulSoup(page, 'html.parser')


class JSONBot(WebBot):
    """
    JSONBot class holding the machinery for building a JSON client.

    :param url:      base URL to the challenge site
    :param auth:     authentication credentials as a tuple
    :param verbose:  debug level
    :param no_proxy: force ignoring the proxy

    Example usage:

      from pybots import JSONBot

      with JSONBot('http://127.0.0.1:8080') as bot:
          print(bot.get("/json").json)
          
    """
    json = None
    
    def __init__(self, *args, **kwargs):
        super(JSONBot, self).__init__(*args, **kwargs)
        self.json = None
        self.session.headers.update({'Content-Type': "application/json"})
    
    def request(self, *args, **kwargs):
        """
        Request a JSON object (see WebBot.request).
        """
        if not kwargs.get('stream'):
            self.json = None  # if the request fails, do not keep the previous result
        return super(JSONBot, self).request(*args, **kwargs)

    @try_and_pass(simplejson.JSONDecodeError)
    def parse(self):
        """
        Parse the requested JSON.
        """
        self.json = None  # this ensures that the json attribute is set
        # when the server does not tell the charset, use the one of JSON (requests could assume ISO-8859-1)
        r = self.response
        try:
            text = r.text if "charset" in r.headers.get('Content-Type', "").lower() else r.content.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = r.text
        self.json = simplejson.loads(text.strip())

