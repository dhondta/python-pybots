#!/usr/bin/env python
# -*- coding: UTF-8 -*-
"""Simple utility objects related to API's.

"""
import random
import re
from datetime import datetime, timedelta
from functools import wraps
from inspect import getattr_static, getfullargspec, getmembers, unwrap
from time import sleep, time
from tinyscript import codext

from ..protocols.http import HTTPBot, JSONBot

SEARCH_BACKENDS = []
try:
    import jmespath
    SEARCH_BACKENDS.append("jmespath")
except ImportError:
    pass
try:
    import jsonpath
    SEARCH_BACKENDS.append("jsonpath")
except ImportError:
    pass
try:
    import yaql
    SEARCH_BACKENDS.append("yaql")
except ImportError:
    pass


__all__ = __features__ = ["apicall", "cache", "htmlentity", "invalidate", "private", "re", "time_throttle", "urlencode",
                          "API", "APIError", "APIObject", "NoResultError", "SearchAPI"]

TIME_THROTTLING = {}


urlencode = lambda s: codext.encode(s, "url")
htmlentity = lambda s: codext.encode(s, "html")


def _freeze(something):
    """
    Small utility function to make a hashable cache key from anything, that is, such that two different values never get
     the same key (including values that Python considers equal, i.e. 1, 1.0 and True).
    
    :param something: any object
    """
    name = type(something).__name__
    if isinstance(something, dict):
        something = tuple(sorted(((_freeze(k), _freeze(v)) for k, v in something.items()), key=repr))
    elif isinstance(something, (list, tuple)):
        something = tuple(_freeze(x) for x in something)
    elif isinstance(something, (set, frozenset)):
        something = tuple(sorted((_freeze(x) for x in something), key=repr))
    try:
        hash(something)
    except TypeError:
        something = repr(something)
    return name, something


def _result(f, self, *args, **kwargs):
    """
    Proxy function to return the result of a method and, if the result is None, in some different use cases, return
     something.
    """
    s = getattr(self, "_parent", self)
    r = f(s, *args, **kwargs)
    if r is None:
        r = s._json
    if isinstance(r, dict):
        err = r.get('error')
        if err is not None and all(m not in str(err) for m in getattr(s, "no_error", [])):
            code = r.get('status') or r.get('code') or r.get('statusCode') or r.get('status_code')
            raise APIError(err, code)
    return r


def apicall(f):
    """
    API method decorator for flagging a method as an API call. If the method returns nothing, the JSON response of its
     request is returned.
    """
    @wraps(f)
    def _wrapper(self, *args, **kwargs):
        s = getattr(self, "_parent", self)
        # when cached, the result was already handled
        return f(s, *args, **kwargs) if getattr(f, "__cached__", False) else _result(f, s, *args, **kwargs)
    unwrap(f).__apicall__ = True
    return _wrapper


def cache(timeout=300, retries=1):
    """
    API method decorator for caching or getting the cached result.
    """
    def _wrapper(f):
        spec = getfullargspec(f)
        multi = len(spec.args) == 1 and spec.varargs is not None
        @wraps(f)
        def _subwrapper(self, *args, **kwargs):
            if multi and len(args) == 0:
                return
            s = getattr(self, "_parent", self)
            force = kwargs.pop('force', False)
            if not s._disable_cache:
                # handle varargs by searching for or writing each item in the cache, letting the request grouped with
                #  non-cached items
                if multi:
                    entries, tmp = {} if s._kind == "json" else [], []
                    for item in args:
                        entry = None if force else s._from_cache(f, (item, ), kwargs)
                        if entry is None:
                            tmp.append(item)
                        elif isinstance(entries, dict):
                            entries[item] = entry
                        else:
                            entries.append(entry)
                    n = retries
                    while len(tmp) > 0 and n > 0:
                        r = _result(f, s, *tmp, **kwargs)
                        for i, e in (list(r.items()) if isinstance(r, dict) else \
                                     list(zip(tmp, r if s._kind == "json" else [r] if len(tmp) == 1 else \
                                                   r.strip("\n").split("\n")))):
                            if e is None or i not in tmp:
                                continue
                            s._to_cache(f, (i, ), kwargs, timeout, entry=e)
                            tmp.remove(i)
                            if s._kind == "json":
                                entries[i] = e
                            else:
                                entries.append(e)
                        n -= 1
                    return entries
                else:
                    entry = None if force else s._from_cache(f, args, kwargs)
                    if entry is None:
                        entry = s._to_cache(f, args, kwargs, timeout)
                    return entry
            else:
                s._logger.debug("Cache disabled")
                return _result(f, s, *args, **kwargs)
        _subwrapper.__cached__ = True
        return _subwrapper
    return _wrapper


def invalidate(*other_f):
    """
    API method decorator for invalidating the cached result of another API method.
    """
    def _wrapper(inner_f):
        @wraps(inner_f)
        def _subwrapper(self, *args, **kwargs):
            s = getattr(self, "_parent", self)
            try:
                return inner_f(s, *args, **kwargs)
            finally:
                f = unwrap(inner_f)
                if getattr(f, "_api_cache_hit", False):
                    delattr(f, "_api_cache_hit")
                else:
                    c = s._api_cache
                    for f in other_f:
                        # the current class may be inherited from an API class, which can be itself inherited ; so,
                        #  recurse on class' base to find the API registry where f's reference is located
                        fid = next((cls.__dict__['_MetaAPI__api_registry'][f] for cls in s.__class__.__mro__ \
                                    if f in cls.__dict__.get('_MetaAPI__api_registry', {})), None)
                        if c.get(fid):
                            c[fid] = {}
                            s._logger.debug("Invalidated cache entry for '%s'" % f)
        return _subwrapper
    return _wrapper


def private(f):
    """
    API method decorator for checking if an API method is public based on a 'public' attribute.
    """
    @wraps(f)
    def _wrapper(self, *args, **kwargs):
        if self.public:
            raise APIError("Only available in the private API")
        return f(self, *args, **kwargs)
    return _wrapper


def time_throttle(seconds_low, seconds_high=None, requests=1):
    """
    API method decorator for setting time throttling on a request method.
    
    NB: this should be put before '@apicall' and '@cache'.
    
    :param seconds_low:  low limit for the time frame in which the maximum number of requests can be achieved
    :param seconds_high: high limit for the time frame
    :param requests:     maximum number of requests during the time frame
    """
    def _wrapper(f):
        @wraps(f)
        def _subwrapper(self, *args, **kwargs):
            if not getattr(self, "_disable_time_throttling", False):
                seconds = seconds_low if seconds_high is None or seconds_high <= seconds_low else \
                          random.uniform(seconds_low, seconds_high)
                t = TIME_THROTTLING.setdefault(self.__class__, [])
                while len(t) > 0 and time() - t[0] >= seconds:
                    t.pop(0)
                while len(t) >= requests:
                    sleep(max(0, seconds - time() + t[0]))
                    t.pop(0)
            r = f(self, *args, **kwargs)
            if not getattr(self, "_disable_time_throttling", False):
                TIME_THROTTLING.setdefault(self.__class__, []).append(time())
            return r
        return _subwrapper
    return _wrapper


class MetaAPI(type):
    """
    API metaclass, for handling child attributes as instances of APIObject's.
    """
    def __new__(meta, name, bases, clsdict, subcls=None):
        subcls = subcls or type.__new__(meta, name, bases, clsdict)
        if subcls.__name__ == "API":
            return subcls
        subcls.__api_registry = {}
        # copy the inherited API objects so that the API calls of this class are not added to its parents
        for k, o in getmembers(subcls, lambda x: isinstance(x, APIObject)):
            setattr(subcls, k, o._bind(None))
        for k, f in getmembers(subcls):
            g = unwrap(f)
            if not hasattr(g, "__apicall__"):
                continue
            n = f.__name__
            # keep function's reference associated to its original name
            subcls.__api_registry[n] = g
            # tokenize the name and create a tree of APIObjects with the tokens
            o, tokens = subcls, n.split("_")
            for i, token in enumerate(tokens):
                if i != len(tokens) - 1:
                    if not hasattr(o, token):
                        setattr(o, token, APIObject())
                    o = getattr(o, token)
                else:
                    delattr(subcls, k)
                    fc = getattr(o, token, None)
                    if fc is None:
                        fc = APIObject()
                        fc.__doc__ = f.__doc__
                        setattr(o, token, fc)
                    fc._APIObject__get = f
        subcls._disable_cache = False
        subcls._disable_time_throttling = False
        return subcls


class API(metaclass=MetaAPI):
    """
    API class, for managing cache.
    
    :param key:                     API key
    :param url:                     API URL
    :param kind:                    http|json
    :param disable_cache:           whether it should be initialized without caching
    :param disable_time_throttling: whether it should be initialized without time throttling
    """
    def __init__(self, key, url=None, kind="json", disable_cache=False, disable_time_throttling=False, **kwargs):
        self._api_cache = {}
        self._api_key = key
        self._disable_cache = disable_cache
        self._disable_time_throttling = disable_time_throttling
        self._kind = kind
        # transform every apicall-decorated method to API objects ; this allows to decompose methods into a hierarchy of
        #  bound objects, e.g. bot.search_host_info => bot.search.host.info ; each instance needs its own objects,
        #  otherwise the last instance would process the API calls of the other ones (i.e. with its own API key)
        for k in dir(type(self)):
            v = getattr_static(type(self), k)
            if isinstance(v, APIObject):
                setattr(self, k, v._bind(self))
        # then select and initialize the underlying bot
        if kind not in ["http", "json"]:
            raise ValueError("bad API type")
        botcls = [HTTPBot, JSONBot][kind == "json"]
        self.__bot = botcls(url or self.url, **kwargs)
    
    def __enter__(self):
        """ Context manager enter method, executing after __init__. """
        self.__bot.__enter__()
        return self
    
    def __exit__(self, *args, **kwargs):
        """ Context manager exit method, for gracefully closing the bot. """
        self.__bot.__exit__(*args, **kwargs)
    
    def _check_apikey(self, msg="missing API key", code=401):
        """ API key check function. """
        if not self._api_key:
            raise APIError(msg, code)
    
    def _from_cache(self, f, args=(), kwargs={}):
        """ Cache request method. """
        if not self._disable_cache:
            id_f, id_a = API._ids(f, args, kwargs)
            c = self._api_cache
            c.setdefault(id_f, {})
            entry = c[id_f].get(id_a)
            if entry is not None and entry[0] > datetime.now():
                # NB: a result holding an error is only cached if this error is to be ignored (see _result)
                self._logger.debug("Got result of '%s' from cache" % f.__name__)
                unwrap(f)._api_cache_hit = True
                return entry[1]
    
    def _request(self, *args, **kwargs):
        """ Binding to bot's request method. """
        # never send an API key to a server whose identity cannot be verified
        if self._api_key:
            kwargs.setdefault('verify', True)
        return self.__bot.request(*args, **kwargs)
    
    def _to_cache(self, f, args=(), kwargs={}, timeout=300, entry=None):
        """ Cache record method. """
        if not self._disable_cache:
            id_f, id_a = API._ids(f, args, kwargs)
            c = self._api_cache
            c.setdefault(id_f, {})
            entry = _result(f, self, *args, **kwargs) if entry is None else entry
            now, entries = datetime.now(), c[id_f]
            # the entries of a function have the same lifetime, hence the first ones are the first to expire
            while len(entries) > 0 and next(iter(entries.values()))[0] <= now:
                del entries[next(iter(entries))]
            entries.pop(id_a, None)  # move the entry to the end if it already exists
            entries[id_a] = (now + timedelta(seconds=timeout), entry)
            self._logger.debug("Cached result of '%s'" % f.__name__)
            return entry
    
    def _toggle_caching(self):
        self._disable_cache = not self._disable_cache
    
    def _toggle_time_throttling(self):
        self._disable_time_throttling = not self._disable_time_throttling
    
    @property
    def _config(self):
        return self.__bot.config
    
    @property
    def _json(self):
        r = getattr(self.__bot, "json", None)
        if r is None:
            if self._response is not None:
                raise APIError("Unexpected response from {}: {}".format(self.__bot.url, self._response.reason),
                               self._response.status_code)
            raise APIError("No response from {} ; check that the server still responds".format(self.__bot.url))
        return r
    
    @_json.setter
    def _json(self, value):
        self.__bot.json = value
    
    @property
    def _logger(self):
        return self.__bot.logger
    
    @property
    def _response(self):
        return getattr(self.__bot, "response", None)
    
    @property
    def _session(self):
        return self.__bot.session
    
    @property
    def _soup(self):
        return getattr(self.__bot, "soup", None)
    
    @staticmethod
    def _ids(f, args, kwargs):
        return f, (_freeze(args), _freeze(kwargs))
    
    @staticmethod
    def _sanitize(key, value):
        v = re.sub(r"\s+", " ", value.strip())
        if re.match(r"\s*([–-]|(blank|none|null)|\((blank|none|null)\)|n/?a)\s*$", v, re.I):
            v = ""
        return key.rstrip(": ").lower().replace(" ", "-"), v


class APIError(Exception):
    def __init__(self, message, code=None):
        self.code = code
        if code:
            message = "{} ({})".format(message, code)
        super(APIError, self).__init__(message)


class APIObject(object):
    """ Dummy API object class, for binding under the main API class. """
    def __init__(self):
        self.__parent = None
    
    def _bind(self, parent):
        """ Make a copy of this object and its children, bound to the given parent. """
        o = APIObject()
        for k, v in self.__dict__.items():
            o.__dict__[k] = v._bind(parent) if isinstance(v, APIObject) else v
        o.__parent = parent
        return o
    
    def __call__(self, *args, **kwargs):
        if '_APIObject__get' in self.__dict__:
            return self.__get(self.__parent, *args, **kwargs)
    
    def __getattr__(self, name):
        a = self.__dict__.get(name)
        if a:
            return a
        p = self.__dict__.get('_APIObject__parent')
        a = getattr(p, name, None)
        if a is None:
            raise AttributeError("'{}' object has no attribute '{}'".format(p.__class__.__name__, name))
        return a
    
    @property
    def _parent(self):
        return self.__parent


class NoResultError(Exception):
    def __init__(self, message="No result for the input request"):
        super(NoResultError, self).__init__(message)


class SearchAPI(API):
    """
    SearchAPI class, for managing cache and a search feature relying on multiple backends.

    :param key:                     API key
    :param url:                     API URL
    :param kind:                    http|json
    :param disable_cache:           whether it should be initialized without caching
    :param disable_time_throttling: whether it should be initialized without time throttling
    :param search_backend:          search backend to be used
    """
    def __init__(self, key, url=None, kind="json", disable_cache=False, disable_time_throttling=False,
                 search_backend=None, **kwargs):
        self.backend = search_backend
        super(SearchAPI, self).__init__(key, url, kind, disable_cache, disable_time_throttling, **kwargs)
    
    def _search(self, query):
        query = str(query)
        if self.__backend == "jmespath":
            return jmespath.search(query, self._json)
        elif self.__backend == "yaql":
            return self.__engine(query).evaluate(data=self._json)
        elif self.__backend == "jsonpath":
            return jsonpath.jsonpath(self._json, query) or []
        else:
            if "(?i)" not in query:
                query = "(?i)" + query
            r = []
            for record in self._json['data']:
                if any(re.search(query, str(v)) for v in record.values()):
                    r.append(record)
            return r
    
    @property
    def backend(self):
        return self.__backend
    
    @backend.setter
    def backend(self, value):
        if value and value not in SEARCH_BACKENDS:
            raise ValueError("Bad search backend")
        if value == "yaql":
            self.__engine = yaql.factory.YaqlFactory().create()
        self.__backend = value

