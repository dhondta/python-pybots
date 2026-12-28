# -*- coding: UTF-8 -*-
"""Mixins for bulk-downloading resources based on a list of URL's.

This mixin allows to add a list-based bulk-download functionality to a WebBot, available through a 'bulk_download()' method.

"""
from itertools import count
from os import makedirs
from os.path import basename, dirname, exists, isdir, isfile, join, normpath, splitext
from tinyscript.helpers.decorators import *
from urllib.parse import unquote, urlparse

from ..web import WebBot


__all__ = ["BulkDownloadMixin"]


@applicable_to(WebBot)
class BulkDownloadMixin(object):
    @try_and_warn("Bulk download failed", trace=True)
    def bulk_download(self, *urls, **kwargs):
        """
        Bulk-download URL's, mixed from a list or from a file.

        :param urls:      list of URL's or request paths
        :param from_file: file with a list of URL's or request paths
        :param dest:      destination folder
        """
        if 'dest' in kwargs:
            kwargs['destination_path'] = kwargs.pop('dest')
        dest = self._get_option('downloader', 'destination_path', ".", kwargs)
        from_file = self._get_option('downloader', 'from_file', None, kwargs)
        urls = list(urls)
        if from_file is not None and isfile(from_file):
            with open(from_file) as f:
                for l in f:
                    l = l.strip()
                    if l != "" and not l.startswith('#') and l not in urls:
                        urls.append(l)
        if len(urls) == 0:
            return
        if not exists(dest):
            makedirs(dest)
        elif not isdir(dest):
            self.logger.error("{} is not a directory !".format(dest))
            return
        for url in urls:
            # make the path relative and resolve its '..' so that the file cannot be written outside of the destination
            path = unquote(urlparse(url).path).replace("\\", "/")
            path, isfolder = normpath("/" + path).lstrip("/"), path.endswith("/")
            filename = "undefined" if isfolder or path == "" else basename(path)
            dirpath = join(dest, path if isfolder else dirname(path))
            filepath = join(dirpath, filename)
            if not exists(dirpath):
                makedirs(dirpath)
            elif exists(filepath):
                # never overwrite a file, including those from a previous download
                name, ext = splitext(filename)
                filepath = next(p for p in (join(dirpath, "{}-{}{}".format(name, i, ext)) for i in count(2)) \
                                if not exists(p))
            self.retrieve(url, filepath)

