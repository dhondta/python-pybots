## General-purpose bots

### `SocketBot`

This generic bot is mostly inspired from this [Gist](https://gist.github.com/leonjza/f35a7252babdf77c8421). It also handles the `socks` proxy of the system's settings (i.e. the `SOCKS_PROXY` environment variable), whose scheme determines the protocol: `socks4://`, `socks5://` or `http://` (that is, using the `CONNECT` method).

![](img/bot-socketbot.png)

It can be instantiated using the following arguments:

**Argument** | **Default** | **Description**
--- | --- | ---
`host` |  | Hostname or IP address
`port` |  | Port number
`disp` | `False` | Display all exchanged messages
`verbose` | `False` | Verbose mode
`prefix` | `False` | Prefix messages for display (i.e. *[SRV]* for the server, *[BOT]* for the bot)
`no_proxy` | `False` | Force ignoring system proxy settings

When a SocketBot is instantiated, it only registers the input arguments as attributes and creates an empty buffer for collecting the received data. In order to initiate a communication, the `connect` method must be used. This way, the associated socket can be reconnected or connections to other remote hosts can be made with the same bot.

For communicating, the bot has six methods:

- `write`: for writing to the socket (using, by default, "\n" as the EOL character) ; it returns the sent data, or an empty string if this failed
- `send`: alias for `write`
- `read`: for reading on the socket a given length of bytes
- `read_until`: for reading blocks until a given pattern is reached
- `receive`: alias for `read` and `read_until`
- `send_receive`: for combining `write` then `read_until`

Each time a read/write method is used, it returns the collected data.

An example of use of the SocketBot class is the Netcat bot (see next section).


### `WebBot`

This generic bot aims to handle an HTTP session using predefined headers and relies on the `requests` library. It holds a `_request` attribute with the `requests.Request` instance and a `response` attribute with the `requests.Response` one. It has also a method for setting a cookie.

![](img/bot-webbot.png)

It can be instantiated using the following arguments:

**Argument** | **Default** | **Description**
--- | --- | ---
`url` |  | URL of the website (e.g. `http://example.com`)
`auth` | `None` | Authentication credentials, as a tuple
`verbose` | `False` | Verbose mode
`no_proxy` | `False` | Force ignoring system proxy settings

For communicating, the bot has a few methods (the first being generic and the others being particularization of the first):

- `request`: generic method for requesting resources, holding a `method` argument for defining the HTTP method to be used
- `get`, `post`, `head`, `options`, `put`, `delete`: `request` method using `method=...`
- `download` (alias: `retrieve`): for saving a resource to a file

At instantiation, HTTP-related methods are dynamically bound so that `get`, `post`, `head`, `options`, `put` and `delete` become available.

Beside the parameters of `requests`, these methods accept the following ones:

**Argument** | **Default** | **Description**
--- | --- | ---
`aheaders` | `None` | Additional HTTP headers, as a dictionary
`random_uagent` | `False` | Use a random User-Agent for this request
`timeout` | `None` | Timeout in seconds
`verify` | `None` | Verify the HTTPS certificate

!!! warning "HTTPS certificates"
    By default, if the certificate of the host cannot be verified, the request is sent again without verification and a warning is logged. Use `verify=True` to make the request fail instead. The API classes always do this when they hold an API key.

-----

## Protocol-related bots

### `TCPBot`

This bot implements a Netcat-like bot that handles a single connection with a remote host, by default executing a preamble that reads from the server up to the first newline and displays the received data.

Here is an example:

```python
with TCPBot(ip_address, port) as nc:
    nc.write("Hello !")
```

Another example, redefining the preamble, writing with a different EOL character:

```python
class MyBot(TCPBot):
    def preamble(self):
        self.read_until(">")

with MyBot(ip_address, port) as nc:
    nc.write("dir", eol="\r\n")
```

### `IRCBot`

This bot aims to manage conversations on an IRC server using a `msg` method. It connects and sends user's data (by default, the nickname is `ircbot` and the full name is `IRC Bot`). It joins the input channel, if any, then executes the user-defined preamble. The `PING` messages of the server are answered automatically.

```python
class MyIRCBot(IRCBot):
    def preamble(self):
        self.msg("hellosrv", "HELLO")

with MyIRCBot(ip_address, port, channel="#a_channel") as irc:
    irc.msg("all", "Hello world!")
```

### `HTTPBot`

This bot is an inherited class of the WebBot in that it adds a parsing of the current response using [`BeautifulSoup`](https://www.crummy.com/software/BeautifulSoup/bs4/doc/), stored in a new `soup` attribute.

```python
with HTTPBot(url) as bot:
    bot.get("/")
    print(bot.soup.prettify())
```

### `JSONBot`

This bot is an inherited class of the WebBot in that it adds a parsing of the current response using the `json` built-in module, stored in a new `json` attribute. Also, while initializing, it automatically adds the right `Content-Type` HTTP header so that the bot communicates with JSON objects.

```python
with JSONBot(url) as bot:
    bot.get("/")
    print(bot.json)
```

-----

## Mixins

These classes add features to a bot. They must come before the bot in the list of parent classes.

**Name** | **Applicable to** | **Description**
--- | --- | ---
`BulkDownloadMixin` | `WebBot` | `bulk_download(*urls, from_file=..., dest=...)` downloads a list of resources to a folder, without overwriting the existing files (e.g. `a.txt`, then `a-2.txt`)
`CrawlerMixin` | `WebBot` | `crawl(url, max_pages=...)` requests the pages of a website by following its links (on the same host)
`PublicHTTPProxyMixin` | `WebBot` | `set_public_proxy(proxy, country=...)` uses a given or a public HTTP proxy
`PublicSocksProxyMixin` | `SocketBot` | `set_public_proxy(country=...)` uses a public Socks proxy
`SendMailMixin` | `SocketBot`, `WebBot` | `send_mail(body, *attachments, **{'from': ..., 'to': ..., 'mailserver': ...})` sends an email

```python
from pybots import CrawlerMixin, HTTPBot

class Crawler(CrawlerMixin, HTTPBot):
    pass

with Crawler("http://example.com") as bot:
    print(bot.crawl(max_pages=10))
```

-----

## API definition classes

### `API`

This class allows to define RESTful API's using HTTP or JSON. It handles caching of request results for sparing exchanges with the remote API's. This is done in combination with multiple method decorators, available in `pybots.core.utils.api`.

**Name** | **Parameters** | **Description**
--- | --- | ---
`apicall` |  | Flags a method as an API call ; its name is split on the underscores, e.g. `search_domain` becomes `api.search.domain(...)`. If it returns nothing, the JSON response is returned.
`cache` | `timeout` (seconds), `retries` | Defines how long the result is kept in the cache. The call can be forced with `force=True`.
`invalidate` | `*other_functions` | Removes the cached results of other methods, given by name, after the call
`private` |  | Flags a method as only usable in private mode (i.e. paid or with an API plan), that is, when the attribute `public` is false
`time_throttle` | `seconds_low`, `seconds_high`, `requests` | Limits the number of requests in the given time frame, which is random if `seconds_high` is given

```python
from pybots.core.utils.api import *

class MyAPI(API):
    url = "https://api.example.com"

    @time_throttle(1)
    def _request(self, method, reqpath, **kwargs):
        super()._request(reqpath, method, aheaders={'X-Api-Key': self._api_key}, **kwargs)

    @apicall
    @cache(300)
    def host_info(self, ip):
        self._request("get", "/host/%s" % ip)

with MyAPI("my-api-key") as api:
    print(api.host.info("1.2.3.4"))
```

An `APIError` is raised when the result holds an `error` key, when the server does not respond or when it does not return JSON. The errors that are not to be considered as such can be listed in the `no_error` class attribute ; the result is then returned (and cached) as is.

```python
class MyAPI(API):
    url = "https://api.example.com"
    no_error = ["No results found"]
```

!!! note "Grouped requests"
    When a method decorated with `cache` only takes a variable number of items (e.g. `def resolve(self, *hostnames)`), each item is cached separately and only the missing ones are requested. The result is a dictionary by item for a JSON API or a list for an HTTP one.

!!! note "Reserved names"
    The first part of the name of an API call must not be the one of another attribute of the class. For instance, with a call named `url_report`, `url` cannot be a class attribute ; give it to the constructor instead.

### `SearchAPI`

This class extends `API` for the services that provide a whole list of records rather than a search feature. The records are stored as `{'data': [...]}` and searched locally. By default, the query is a case-insensitive regular expression. The `backend` attribute (or the `search_backend` argument) selects another query language: `jmespath`, `jsonpath` or `yaql`, if the related package is installed.
