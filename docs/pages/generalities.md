## Overview

Each bot class is implemented as a context manager and has a basic configured logger attached. It can thus be instantiated in a clear and straightforward way. Here is an example:

```python
from pybots import TCPBot

class MyBot(TCPBot):
    def precompute(self):
        self.lookup_table = ...

    def preamble(self):
        self.read_until('>')

with MyBot("remote_host", 1234) as bot:
    bot.write("Hello!")
    data = bot.read_until("hash: ")
    hash = data.split("hash: ")[-1]
    hash = bot.lookup_table[hash]
    bot.write(hash)
```

Note that, if a bot is used behind a proxy, it will use system's proxy settings. This behavior can be bypassed by using `no_proxy=True` while instantiating the bot.

```python
with MyBot("LAN_host", 1234, no_proxy=True) as bot:
    ...
```

-----

## Getting help

Each module is documented. Python's built-in `help` function can thus be used to get help from an interactive console.

```pycon
>>> from pybots import HTTPBot
>>> help(HTTPBot)
Help on class HTTPBot in module pybots.core.protocols.http:

class HTTPBot(pybots.core.web.WebBot)
 |  HTTPBot(url, auth=None, verbose=False, no_proxy=False, random_uagent=False)
 [...]
```

-----

## Features

Each bot comes with the following features (in order of precedence), inherited from the template:

- **Logging**: Each bot has its own logger, whose format and level can be reconfigured with the public method named `configure`. The verbose mode is a boolean and configures the bot for debugging if the value is true.

```python hl_lines="2"
""" verbose mode example """
with Bot(..., verbose=True) as bot:
    # debug messages will be displayed
    # if verbose=False, logging is configured to INFO
```

```python hl_lines="3"
""" logging reconfiguration example """
with Bot(...) as bot:
    bot.configure(new_log_message_format, new_date_format, verbose=True)
```

!!! note "Default formats"
    * Messages: `%(asctime)s [%(levelname)s] %(name)s %(message)s`
    * Dates: `%H:%M:%S`

- **System proxy settings**: When the bot starts, it gets the system proxy settings to work with (`no_proxy=False` by default). The hosts excluded with the `NO_PROXY` environment variable are contacted directly. This behavior can be overridden by setting `no_proxy=True`.

```python hl_lines="2"
""" no proxy example """
with Bot(..., no_proxy=True) as bot:
    # the bot ignores the proxy settings
```

- **Pre/Post-computation**: By default, when a bot is initialized, it tries to execute a public method named `precompute` if it exists. This allows to perform computations BEFORE the context of the bot is entered. Similarly, when a bot comes to the end of its execution, it tries to execute a public method named `postcompute` if it exists. This allows to perform computations AFTER bot's communication has ended, just before exiting the context.

```python hl_lines="3 4 6 7 8"
""" precomputation example """
class MyBot(Bot):
    def postcompute(self):
        # perform some computation

    def precompute(self):
        # perform some computation
        # create attributes for use in bot's context

with MyBot(...) as bot:
    # use bot's precomputed attributes
    # let the bot postcompute other stuffs
```

!!! note "Default behavior"
    Fail-open (the bot continues if the pre/post-computation fails and provides a warning)

- **Pre/Post-amble**: By default, when bot's context is entered, it tries to execute a public method named `preamble` if it exists. This allows to play a preamble with the remote host to keep bot's context code clean. Similarly, when a bot comes to the end of its context, it tries to execute a public method named `postamble` if it exists. This allows to perform actions before bot's communication has ended, thus before exiting the context.

```python hl_lines="3 4 6 7"
""" preamble example """
class MyBot(Bot):
    def postamble(self):
        # play some postamble commands

    def preamble(self):
        # play some preamble commands

with MyBot(...) as bot:
    # start using the bot without caring for the pre/post-amble actions
```

!!! note "Default behavior"
    Fail-close (the bot crashes if the preamble fails and displays the exception with its traceback)

- **Password testing**: If a bot defines an `auth` method that tells whether a password is valid, it gets the methods of the table below. Each of them returns the password found or, with `stop=False`, the list of all the valid ones. If `username` is given, it is passed to `auth` before the password.

**Method** | **Passwords tried**
--- | ---
`dictionary(path)` | The lines of a file
`bruteforce(maxlen, alphabet=..., minlen=1)` | All the combinations of an alphabet
`bruteforce_mask(mask)` | Those matching a mask, e.g. `?d?d?d`
`bruteforce_pin(length=4)` | The PIN codes of the given length
`bruteforce_re(regex)` | Those matching a regular expression

```python
from pybots import HTTPBot

class LoginBot(HTTPBot):
    def auth(self, username, password):
        self.post("/login", data={'username': username, 'password': password})
        return "Invalid credentials" not in self.response.text

with LoginBot("http://challenge.example.com") as bot:
    password = bot.dictionary("passwords.txt", username="admin")
```

!!! warning "Authorization"
    Only test the passwords of systems that you own or that you are explicitly allowed to test.

-----

## Handling errors

Depending on what fails, a bot either stops the program or lets it continue:

**Failure** | **Behavior**
--- | ---
Connection of a `SocketBot`, `FTPBot` or `SMTPBot` | The error is logged and the program exits (`SystemExit`)
HTTP request without response | A warning is logged and `response` is `None`
Reading or writing on a closed connection, or pattern not found | An empty string is returned
FTP command or sending of an email | A warning is logged and `None` is returned
Call of an [API class](apis.md) | An `APIError` is raised

When many hosts are contacted, `SystemExit` can be caught in order to go on with the next one:

```python
from pybots.core.ssocket import SocketBot

for host in ["host1.example.com", "host2.example.com"]:
    try:
        with SocketBot(host, 22) as bot:
            bot.connect(timeout=3)
            print(host, bot.read())
    except SystemExit:
        print(host, "is not reachable")
```

