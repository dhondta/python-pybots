# -*- coding: UTF-8 -*-
import builtins
import gc
import logging
import os
import sys
import weakref
from pybots.core import template
from pybots.core.template import Template

from .utils import *


class Bot(Template):
    def __init__(self, *args, **kwargs):
        self.steps = []
        super().__init__(*args, **kwargs)

    def precompute(self):
        self.steps.append("precompute")

    def preamble(self):
        self.steps.append("preamble")

    def postamble(self):
        self.steps.append("postamble")

    def postcompute(self):
        self.steps.append("postcompute")

    def close(self):
        self.steps.append("close")


class AuthBot(Template):
    def auth(self, username, password=None, **kwargs):
        self.kwargs = kwargs
        return (password or username) in ["21", "22"]


class TestTemplate(BaseTestCase):
    def test_steps(self):
        with Bot() as bot:
            bot.steps.append("context")
        self.assertEqual(bot.steps, ["precompute", "preamble", "context", "postamble", "close", "postcompute"])
        with self.assertRaises(RuntimeError):
            with Bot() as bot:
                raise RuntimeError
        self.assertEqual(bot.steps, ["precompute", "preamble", "close"])

    def test_config(self):
        bot = Bot()
        bot['section', 'option'] = "value"
        self.assertEqual(bot['section', 'option'], "value")
        self.assertEqual(bot['section'], {'option': "value"})
        self.assertEqual(bot._get_option('section', 'other', "default"), "default")
        self.assertEqual(bot._get_option('section', 'option', None, {'option': "new"}), "new")
        bot['bad'] = "value"

    def test_logging(self):
        bot = Bot()
        self.assertEqual(bot.logger.level, logging.INFO)
        root = list(logging.getLogger().handlers)
        n = len(bot.logger.handlers)
        bot.configure("%(message)s", "%H", verbose=True)
        self.assertEqual(bot.logger.level, logging.DEBUG)
        self.assertEqual(bot['logging', 'log_format'], "%(message)s")
        self.assertEqual(len(bot.logger.handlers), n)
        self.assertEqual(logging.getLogger().handlers, root)
        bot.configure(verbose=False)
        self.assertEqual(bot['logging', 'log_format'], "%(message)s")
        self.assertEqual(bot.logger.level, logging.INFO)

    def test_attacks(self):
        bot = AuthBot()
        self.assertEqual(bot.bruteforce(2, alphabet="12"), "21")
        self.assertEqual(bot.bruteforce(2, alphabet="12", stop=False), ["21", "22"])
        self.assertEqual(bot.bruteforce_mask("?d2", username="user", realm="test"), "22")
        self.assertEqual(bot.kwargs, {'realm': "test"})
        self.assertIn("bruteforce_pin", bot.bruteforce_pin.__doc__)
        self.assertFalse(hasattr(Bot(), "bruteforce"))

    def test_proxy_settings(self):
        with patch.dict("os.environ", {'HTTP_PROXY': "http://proxy:3128"}):
            self.assertEqual(Bot()['proxies', 'http'], "http://proxy:3128")
            self.assertEqual(Bot(no_proxy=True)['proxies'], {})

    def test_interruption(self):
        with self.assertRaises(KeyboardInterrupt):
            with Bot() as bot:
                raise KeyboardInterrupt
        # the answer is still submitted when the user interrupts the bot
        self.assertEqual(bot.steps, ["precompute", "preamble", "postamble", "close", "postcompute"])
        bot.__exit__(None, None, None)  # exiting twice has no effect
        self.assertEqual(len(bot.steps), 5)

    def test_ipython(self):
        calls = []
        with patch.object(builtins, "__IPYTHON__", True, create=True), \
             patch.object(template, "quit", lambda **kw: calls.append(kw), create=True):
            with Bot():
                pass
        self.assertEqual(calls, [{'keep_kernel': True}])
        try:
            e = template.IpyExit()
            self.assertIsNot(sys.stderr, sys.__stderr__)
            del e
            self.assertIs(sys.stderr, sys.__stderr__)
        finally:
            sys.stderr = sys.__stderr__

    def test_package_information(self):
        from pybots import __info__
        with open(os.path.join(os.path.dirname(__info__.__file__), "VERSION.txt")) as f:
            self.assertEqual(__info__.__version__, f.read().strip())
        self.assertIn("2018", __info__.__copyright__)

    def test_unused_bots_are_freed(self):
        bot = Bot()
        ref = weakref.ref(bot)
        self.assertIn(bot, Template.bots['Bot'])
        del bot
        gc.collect()
        self.assertIsNone(ref())
