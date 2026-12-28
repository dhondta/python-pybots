# -*- coding: UTF-8 -*-
from datetime import datetime, timedelta
from pybots.core.utils import api
from pybots.core.utils.api import *

from .utils import *


class BaseTestAPI(API):
    url = "http://127.0.0.1:1"

    def __init__(self, *args, **kwargs):
        self.calls = []
        self.public = True
        super().__init__(*args, **kwargs)

    @apicall
    @cache(300)
    def item(self, arg=None, **kwargs):
        """ Item doc """
        self.calls.append((arg, kwargs))
        return {'n': len(self.calls)}

    @apicall
    @invalidate("item")
    def item_delete(self):
        return {}

    @apicall
    def item_key(self):
        return self._api_key

    @apicall
    @private
    def item_private(self):
        return "private"

    @apicall
    def item_error(self, error, **kwargs):
        return _error(self, error, **kwargs)

    @apicall
    @cache(300, 2)
    def names(self, *ids):
        self.calls.append(ids)
        return {i: None if i == "none" else i.upper() for i in ids}


@cache()
def _error(self, error, **kwargs):
    return dict(kwargs, error=error)


class ChildAPI(BaseTestAPI):
    @apicall
    def item_child(self):
        return "child"


class TestAPI(BaseTestCase):
    def test_cache(self):
        a = BaseTestAPI("key")
        self.assertEqual(a.item.__doc__ is None, False)
        for args in [(1, ), (True, ), (1., ), ("1", ), (-1, ), (-2, ), ([1], ), ([2], ), ({'a': [1]}, )]:
            n = len(a.calls)
            self.assertEqual(a.item(*args), {'n': n + 1})
            self.assertEqual(a.item(*args), {'n': n + 1})
        self.assertEqual(a.item(x=1), {'n': 10})
        self.assertEqual(a.item(x=1), {'n': 10})
        self.assertEqual(a.item(x=1, force=True), {'n': 11})
        # expiration
        with patch.object(api, "datetime") as dt:
            dt.now.return_value = datetime.now() + timedelta(seconds=299)
            self.assertEqual(a.item(x=1), {'n': 11})
            dt.now.return_value = datetime.now() + timedelta(seconds=301)
            self.assertEqual(a.item(x=1), {'n': 12})
        a._toggle_caching()
        self.assertEqual(a.item(x=1, force=True), {'n': 13})
        self.assertEqual(a.item(x=1), {'n': 14})

    def test_invalidation(self):
        for cls in [BaseTestAPI, ChildAPI]:
            a = cls("key")
            self.assertEqual([a.item(), a.item()], [{'n': 1}] * 2)
            a.item.delete()
            self.assertEqual(a.item(), {'n': 2})

    def test_grouped_cache(self):
        a = BaseTestAPI("key")
        self.assertIsNone(a.names())
        self.assertEqual(a.names("a", "b"), {'a': "A", 'b': "B"})
        self.assertEqual(a.names("a", "b", "c"), {'a': "A", 'b': "B", 'c': "C"})
        self.assertEqual(a.calls, [("a", "b"), ("c", )])
        self.assertEqual(a.names("none"), {})
        self.assertEqual(len(a.calls), 4)

    def test_instances(self):
        a, b, c = BaseTestAPI("A"), BaseTestAPI("B"), ChildAPI("C")
        self.assertEqual([x.item.key() for x in (a, b, c)], ["A", "B", "C"])
        self.assertEqual(c.item.child(), "child")
        self.assertRaises(AttributeError, lambda: a.item.child)

    def test_private_and_errors(self):
        a = BaseTestAPI("A")
        self.assertRaises(APIError, a.item.private)
        a.public = False
        self.assertEqual(a.item.private(), "private")
        with self.assertRaisesRegex(APIError, r"^bad \(400\)$"):
            a.item.error("bad", code=400)
        a.no_error = ["ignored"]
        self.assertEqual(a.item.error("ignored"), {'error': "ignored"})
        self.assertRaises(APIError, BaseTestAPI(None)._check_apikey)
        self.assertRaises(ValueError, BaseTestAPI, None, kind="bad")
        self.assertRaises(APIError, lambda: a._json)

    def test_requests(self):
        with http_server({'GET /': (401, "<p>no</p>")}) as (url, _):
            with BaseTestAPI("A", url=url) as a:
                a._request("/", "get")
                with self.assertRaisesRegex(APIError, "401"):
                    a._json
        for key, verify in [("A", True), (None, None)]:
            a = BaseTestAPI(key)
            with patch.object(a._API__bot, "request") as m:
                a._request("/", "get")
            self.assertEqual(m.call_args[1].get('verify'), verify)

    def test_time_throttling(self):
        class Dummy:
            _disable_time_throttling = False
        for args, bounds in [((10, ), (10, 10)), ((10, 20), (10, 20))]:
            now, sleeps = [1000.], []

            def sleep(seconds):
                sleeps.append(seconds)
                now[0] += seconds
            api.TIME_THROTTLING.clear()
            f = time_throttle(*args, requests=2)(lambda self: None)
            with patch.object(api, "time", lambda: now[0]), patch.object(api, "sleep", sleep), \
                 patch.object(api.random, "uniform", lambda a, b: b):
                for _ in range(3):
                    f(Dummy())
            self.assertEqual(sleeps, [bounds[1]])

    def test_search(self):
        class Search(SearchAPI):
            url = "http://127.0.0.1:1"
        a = Search(None)
        a._json = {'data': [{'a': "Test", 'b': "test"}, {'a': "other"}]}
        self.assertEqual(a._search("TEST"), [{'a': "Test", 'b': "test"}])
        self.assertRaises(ValueError, Search, None, search_backend="bad")
        self.assertIsNone(a.backend)
        self.assertEqual(API._sanitize("Some Key: ", " n/a "), ("some-key", ""))

    def test_ignored_error_from_cache(self):
        class NoErrorAPI(BaseTestAPI):
            no_error = ["ignored"]

            @apicall
            @cache(300)
            def item_ignored(self):
                self.calls.append(None)
                return {'error': "ignored"}
        a = NoErrorAPI("A")
        for _ in range(2):  # the second time, from the cache
            self.assertEqual(a.item.ignored(), {'error': "ignored"})
        self.assertEqual(len(a.calls), 1)

    def test_grouped_cache_for_other_results(self):
        class ListAPI(API):
            url = "http://127.0.0.1:1"
            calls = []

            @apicall
            @cache(300)
            def lines(self, *items):
                self.calls.append(items)
                return "\n".join(i.upper() for i in items)

            @apicall
            @cache(300)
            def dicts(self, *items):
                self.calls.append(items)
                return {i: {'name': i} for i in items}
        a = ListAPI(None, kind="http")
        self.assertEqual(a.lines("a", "b"), ["A", "B"])
        self.assertEqual(a.lines("a", "b"), ["A", "B"])
        self.assertEqual(a.calls, [("a", "b")])
        # the way the results are formatted must not depend on the cache
        a = ListAPI(None)
        a.calls.clear()
        r = a.dicts("a", "b")
        self.assertEqual(r, {'a': {'name': "a"}, 'b': {'name': "b"}})
        self.assertEqual(a.dicts("a", "b"), r)
        self.assertEqual(len(a.calls), 1)

    def test_cache_keys(self):
        class Unhashable:
            __hash__ = None

            def __repr__(self):
                return "unhashable"
        self.assertEqual(api._freeze({2, 1}), api._freeze({1, 2}))
        self.assertNotEqual(api._freeze({1, 2}), api._freeze([1, 2]))
        self.assertEqual(api._freeze(Unhashable()), ("Unhashable", "unhashable"))

    def test_attributes(self):
        a = BaseTestAPI("A")
        self.assertIs(a.item._parent, a)
        self.assertIs(a._session, a._API__bot.session)
        self.assertIs(a._config, a._API__bot.config)
        self.assertEqual(a.item._api_key, "A")  # attributes of the parent are reachable
        self.assertFalse(a._disable_time_throttling)
        a._toggle_time_throttling()
        self.assertTrue(a._disable_time_throttling)
        self.assertIn("No result", str(NoResultError()))
        o = APIObject()
        o.__dict__['x'] = 1
        self.assertEqual(o.__getattr__("x"), 1)
        self.assertIsNone(o())

    def test_time_frame(self):
        class Dummy:
            pass
        now, sleeps = [1000.], []
        api.TIME_THROTTLING.clear()
        f = time_throttle(10)(lambda self: None)
        with patch.object(api, "time", lambda: now[0]), patch.object(api, "sleep", sleeps.append):
            f(Dummy())
            now[0] += 11  # the time frame is over
            f(Dummy())
        self.assertEqual(sleeps, [])

    def test_search_backends(self):
        class Search(SearchAPI):
            url = "http://127.0.0.1:1"
        for backend, query, expected in [("jmespath", "data[?a=='x'].b", [1]), ("jsonpath", "$.data[*].b", [1, 2]),
                                         ("jsonpath", "$.missing", []), ("yaql", "$.data.where($.a = x).b", [1])]:
            with self.subTest(backend):
                if backend not in api.SEARCH_BACKENDS:
                    self.skipTest("%s is not installed" % backend)
                a = Search(None, search_backend=backend)
                a._json = {'data': [{'a': "x", 'b': 1}, {'a': "y", 'b': 2}]}
                self.assertEqual(list(a._search(query)), expected)

    def test_expired_entries_are_dropped(self):
        a = BaseTestAPI("A")
        with patch.object(api, "datetime") as dt:
            dt.now.return_value = now = datetime.now()
            for i in range(10):
                a.item(i)
            dt.now.return_value = now + timedelta(seconds=200)
            a.item(0, force=True)  # renewed
            entries, = a._api_cache.values()
            self.assertEqual(len(entries), 10)
            dt.now.return_value = now + timedelta(seconds=301)
            a.item("new")
            self.assertEqual(len(entries), 2)
            n = len(a.calls)
            a.item(0)
            self.assertEqual(len(a.calls), n)
