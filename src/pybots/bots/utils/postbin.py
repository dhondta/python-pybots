#!/usr/bin/env python
# -*- coding: UTF-8 -*-
"""Bot client for managing bins on https://postb.in.

"""
import random
import re
from datetime import datetime

from ...core.protocols.http import JSONBot


__all__ = ["PostBinBot"]

URL = "https://www.postb.in/"


class PostBinBot(JSONBot):
    """
    PostBinBot class for creating bins, that is, URL's collecting the requests that they receive.

    :param clean:  remove the bins of this bot when closing it
    :param args:   JSONBot arguments
    :param kwargs: JSONBot keyword-arguments

    Example usage:

      from pybots import PostBinBot

      with PostBinBot(clean=True) as bot:
          b = bot.create()
          # send something to b.url, then get the first request received
          print(b.pop().body)
    """
    # Bin representation, parsed through the JSON received from the API
    class Bin(object):
        # Request representation, parsed through the JSON received from the API
        class Request(object):
            def __init__(self, json):
                self.__dict__.update(json)
    
        def __init__(self, json):
            self.id      = json["binId"]
            self.created = json["now"]
            self.expires = json["expires"]
        
        def __get(self, path):
            """
            Get a request from the bin, unless the bin was removed from the list or the request does not exist.
            """
            bot = getattr(self, "bot", None)
            if bot is None:
                return
            bot.get("/api/bin/{}/req/{}".format(self.id, path))
            if bot.response is not None and bot.response.status_code == 200:
                return PostBinBot.Bin.Request(bot.json)
        
        def pop(self):
            """
            Get and remove the first request from the bin.
            
            :return: Request object popped, or None if the bin is empty
            """
            return self.__get("shift")
        
        def request(self, reqid):
            """
            Get a specific request from the bin.
            
            :param reqid: request identifier
            :return:      Request object selected
            """
            return self.__get(reqid)
        
        @property
        def expired(self):
            return int(datetime.now().timestamp() * 1000) >= self.expires
        
        @property
        def url(self):
            return URL + self.id
    
    def __init__(self, *args, **kwargs):
        self.__clean = kwargs.pop("clean", False)
        self._bins = []
        super(PostBinBot, self).__init__(URL, *args, **kwargs)
    
    def bin(self, binid):
        """
        Select a given bin from the list.
        
        :param binid: bin identifier
        :return:      Bin object selected or None if it does not exist
        """
        if not re.search(r"^[\w-]+$", binid):
            return
        for b in self._bins:
            if b.id == binid:
                if b.expired:
                    delattr(b, "bot")
                    self._bins.remove(b)
                    self.logger.debug("Bin '{}' expired".format(b.id))
                    return
                return b
        self.get("/api/bin/{}".format(binid))
        if self.response is not None and self.response.status_code == 200:
            b = PostBinBot.Bin(self.json)
            b.bot = self
            self._bins.append(b)
            return b
    
    def clear(self):
        """
        Clear the complete list of bins.
        """
        for binid in self.binids:
            self.delete(binid)
    
    def close(self):
        """
        Clear the bins before leaving.
        """
        if self.__clean:
            self.clear()
        super(PostBinBot, self).close()
    
    def create(self):
        """
        Create a new bin in the list.

        :return: Bin object created, or None if the creation failed
        """
        self.post("/api/bin")
        if self.response is not None and self.response.status_code == 201:
            b = PostBinBot.Bin(self.json)
            b.bot = self
            self._bins.append(b)
            return b
    
    def delete(self, binid):
        """
        Remove the given bin from the list.

        :param binid: bin identifier
        """
        self.pop(binid)
    
    def pick(self):
        """
        Pick a random bin from the list.
        
        :return: random Bin object, or None if the list is empty
        """
        return random.choice(self._bins) if len(self._bins) > 0 else None
    
    def pop(self, binid):
        """
        Pop the given bin from the list.

        :param binid: bin identifier
        :return:      Bin object removed from the list, or None if it does not exist or was already expired
        """
        b = self.bin(binid)
        if b is None:
            return
        self.request("/api/bin/{}".format(b.id), "DELETE")
        delattr(b, "bot")
        self._bins.remove(b)
        return b
    
    @property
    def binids(self):
        return [b.id for b in self._bins]

