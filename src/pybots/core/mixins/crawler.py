# -*- coding: UTF-8 -*-
"""Mixins for crawling Web pages.

This mixin allows to add a crawling functionality to a bot, available through a 'crawl(url)' method.

"""
from bs4 import BeautifulSoup
from collections import deque
from tinyscript.helpers.decorators import *
from urllib.parse import urldefrag, urljoin, urlparse
from user_agent import generate_user_agent

from ..web import WebBot


__all__ = ["CrawlerMixin"]


@applicable_to(WebBot)
class CrawlerMixin(object):
    @try_and_warn("Crawling failed", trace=True)
    def crawl(self, url=None, *args, **kwargs):
        """
        Crawl the given URL, following the links to the same host. Each page is requested only once ; the crawled URL's
         are collected in self.crawled_urls.
        
        :param url:           URL to be crawled
        :param args:          arguments to be passed to self.get()
        :param random_uagent: randomize the User-Agent
        :param google_bot:    set the User-Agent of a Google bot
        :param max_pages:     maximum number of pages to be requested (default: no limit)
        :param kwargs:        keyword-arguments to be passed to self.get()
        :return:              list of crawled URL's
        """
        ragent = self._get_option('crawler', 'random_uagent', False, kwargs)
        gbot = self._get_option('crawler', 'google_bot', False, kwargs)
        limit = self._get_option('crawler', 'max_pages', None, kwargs)
        for option in ["random_uagent", "google_bot", "max_pages"]:
            kwargs.pop(option, None)
        headers = dict(kwargs.pop('aheaders', None) or {})
        if gbot and not ragent:
            headers['User-Agent'] = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
        self.crawled_urls = getattr(self, "crawled_urls", [])
        start = urldefrag(urljoin(self.url, url or self.url)).url
        host, queue, seen, n = urlparse(start).netloc, deque([start]), {start}, 0
        while len(queue) > 0 and (limit is None or n < limit):
            url = queue.popleft()
            n += 1
            if ragent:
                headers['User-Agent'] = generate_user_agent()
            self.get(url, *args, aheaders=headers, **kwargs)
            if self.response is None or self.response.status_code != 200:
                continue
            self.crawled_urls.append(url)
            if "html" not in self.response.headers.get('Content-Type', "html"):
                continue
            # an HTTPBot already parsed the page
            soup = getattr(self, "soup", None) or BeautifulSoup(self.response.content, 'html.parser')
            for link in soup.find_all('a', href=True):
                # NB: the links are relative to the final URL, in case of redirection
                link = urldefrag(urljoin(self.response.url, link['href'])).url
                parsed = urlparse(link)
                if parsed.scheme in ["http", "https"] and parsed.netloc == host and link not in seen:
                    seen.add(link)
                    queue.append(link)
        return self.crawled_urls
