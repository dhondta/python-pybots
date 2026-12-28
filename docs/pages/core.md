## General-purpose bots

### `SocketBot`

This generic bot is mostly inspired from this [Gist](https://gist.github.com/leonjza/f35a7252babdf77c8421). It also handles the `socks` proxy of the system's settings (i.e. the `SOCKS_PROXY` environment variable), whose scheme determines the protocol: `socks4://`, `socks5://` or `http://` (that is, using the `CONNECT` method).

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

For communicating, the bot has six methods (their default values can be changed with the `eol` and `block_size` attributes):

- `write`: for writing to the socket (using, by default, "\n" as the EOL character) ; it returns the sent data, or an empty string if this failed
- `send`: alias for `write`
- `read`: for reading on the socket a given length of bytes
- `read_until`: for reading blocks until a given pattern is reached
- `receive`: alias for `read` and `read_until`
- `send_receive`: for combining `write` then `read_until`

Each time a read/write method is used, it returns the collected data. The data that follows the pattern of `read_until` is kept in the `buffer` attribute for the next call.

The pattern can be a string, a list of strings (the first one of the list that is found) or a compiled regular expression. `read_until` gives up after `limit` blocks (10 by default), hence this must be increased for long outputs. When the connection is closed by the remote host, reading returns an empty string.

`connect` accepts a new `host` and/or `port`, as well as a `timeout` in seconds. This example gets the banners of two services with the same bot:

```python
from pybots.core.ssocket import SocketBot

with SocketBot("server.example.com", 22) as bot:
    bot.connect(timeout=3)
    print(bot.read())
    bot.connect(port=25, timeout=3)
    print(bot.read())
```

!!! note "Binary data"
    `write` accepts bytes but the received data is always decoded as UTF-8, the invalid bytes being replaced. These bots are thus meant for text protocols.


### `WebBot`

This generic bot aims to handle an HTTP session using predefined headers and relies on the `requests` library. It holds a `_request` attribute with the `requests.Request` instance and a `response` attribute with the `requests.Response` one.

It can be instantiated using the following arguments:

**Argument** | **Default** | **Description**
--- | --- | ---
`url` |  | URL of the website (e.g. `http://example.com`)
`auth` | `None` | Authentication credentials, as a tuple
`verbose` | `False` | Verbose mode
`no_proxy` | `False` | Force ignoring system proxy settings
`random_uagent` | `False` | Use a random User-Agent for the whole session

The current session is in the `session` attribute and the cookies to be sent can be set with the `cookie` one.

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

**I want to...** | **Bot**
--- | ---
get and parse a Web page | [`HTTPBot`](#httpbot)
use a REST API | [`JSONBot`](#jsonbot)
talk to a TCP service | [`TCPBot`](#tcpbot)
exchange datagrams | [`UDPBot`](#udpbot)
log in to a network device | [`TelnetBot`](#telnetbot)
transfer files | [`FTPBot`](#ftpbot)
send emails | [`SMTPBot`](#smtpbot)
chat on an IRC channel | [`IRCBot`](#ircbot)
drive a local program | [`ProcessBot`](#processbot)

### `TCPBot`

This bot implements a Netcat-like bot that handles a single connection with a remote host, by default executing a preamble that reads from the server up to the first newline and displays the received data. If the server does not send a line first, redefine the preamble, as in the examples below ; otherwise, the bot waits for it.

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

Answering to a series of questions, e.g. for a programming challenge, with a regular expression as the pattern:

```python
import re
from pybots import TCPBot

QUESTION = re.compile(r"(\d+) \+ (\d+) = ")

class QuizBot(TCPBot):
    def preamble(self):  # the first question directly follows the connection
        pass

with QuizBot("challenge.example.com", 1337) as bot:
    for _ in range(100):
        a, b = QUESTION.search(bot.read_until(QUESTION)).groups()
        bot.write(str(int(a) + int(b)))
    print(bot.read_until("}"))  # the flag
```

Using a protocol whose lines end with `\r\n` and displaying the whole conversation, with *[SRV]* and *[BOT]* prefixes:

```python
from pybots import TCPBot

class POP3Bot(TCPBot):
    eol = "\r\n"

    def command(self, command):
        return self.send_receive(command, "\r\n")

with POP3Bot("mail.example.com", 110, disp=True, prefix=True) as bot:
    if bot.command("USER me").startswith("+OK"):
        bot.command("QUIT")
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

Answering to a command sent on a channel, until the connection is closed:

```python
import re
import time
from pybots import IRCBot

COMMAND = re.compile(r":([^!\s]+)\S* PRIVMSG (#\S+) :!time")

with IRCBot("irc.example.com", channel="#bots", nickname="clock") as irc:
    while True:
        line = irc.read_until("\n")
        if line == "":  # connection closed
            break
        m = COMMAND.match(line)
        if m:
            user, channel = m.groups()
            irc.msg(channel, "{}: it is {}".format(user, time.strftime("%H:%M")))
```

Sending a notification to several channels:

```python
from pybots import IRCBot

with IRCBot("irc.example.com", nickname="notifier") as irc:
    for channel in ["#dev", "#ops"]:
        irc.join(channel)
        irc.msg(channel, "Version 2.0 is released")
```

### `HTTPBot`

This bot is an inherited class of the WebBot in that it adds a parsing of the current response using [`BeautifulSoup`](https://www.crummy.com/software/BeautifulSoup/bs4/doc/), stored in a new `soup` attribute.

```python
with HTTPBot(url) as bot:
    bot.get("/")
    print(bot.soup.prettify())
```

Extracting data from a page, with parameters in the URL and an additional header:

```python
from pybots import HTTPBot

with HTTPBot("https://www.example.com") as bot:
    bot.get("/search", params={'q': "pybots"}, aheaders={'Referer': bot.url}, timeout=10)
    if bot.response is not None and bot.response.status_code == 200:
        for link in bot.soup.select("a[href]"):
            print(link.text, link['href'])
```

Logging in through a form protected by a CSRF token, then downloading a file. The cookies of the session are kept between the requests:

```python
from pybots import HTTPBot

with HTTPBot("https://www.example.com") as bot:
    bot.get("/login")
    token = bot.soup.find("input", {'name': "csrf"})['value']
    bot.post("/login", data={'user': "me", 'password': "secret", 'csrf': token})
    bot.download("/files/report.pdf", "report.pdf")
```

Using HTTP basic authentication, or the cookie of an existing session:

```python
from pybots import HTTPBot

with HTTPBot("https://www.example.com", auth=("me", "secret")) as bot:
    bot.get("/private")

with HTTPBot("https://www.example.com") as bot:
    bot.cookie = "session=0123456789abcdef"
    bot.get("/private")
```

### `JSONBot`

This bot is an inherited class of the WebBot in that it adds a parsing of the current response using the `json` built-in module, stored in a new `json` attribute. Also, while initializing, it automatically adds the right `Content-Type` HTTP header so that the bot communicates with JSON objects.

```python
with JSONBot(url) as bot:
    bot.get("/")
    print(bot.json)
```

Creating then removing an object. An object is sent as JSON with the `json` parameter:

```python
from pybots import JSONBot

with JSONBot("https://api.example.com") as bot:
    bot.post("/users", json={'name': "Alice"}, aheaders={'Authorization': "Bearer my-token"})
    if bot.response is not None and bot.response.status_code == 201:
        bot.delete("/users/{}".format(bot.json['id']))
```

Collecting the results that are spread over several pages:

```python
from pybots import JSONBot

users, page = [], 1
with JSONBot("https://api.example.com") as bot:
    while True:
        bot.get("/users", params={'page': page})
        if not bot.json:
            break
        users.extend(bot.json)
        page += 1
```

### `UDPBot`

This bot exchanges datagrams with the same methods as the `TCPBot`: each write sends a single datagram and each read gets a single one. If nothing is received within the `timeout` (5 seconds by default), reading returns an empty string and the bot can still be used.

```python
from pybots import UDPBot

with UDPBot(ip_address, port) as bot:
    print(bot.send_receive("hello"))
```

As datagrams can be lost, a request may have to be sent again:

```python
from pybots import UDPBot

with UDPBot("server.example.com", 9999, timeout=1) as bot:
    for _ in range(3):
        answer = bot.send_receive("status")
        if answer != "":
            print(answer)
            break
```

Sending a message without waiting for an answer, e.g. to a syslog server. `eol=""` avoids adding a newline to the datagram:

```python
from pybots import UDPBot

with UDPBot("logs.example.com", 514) as bot:
    bot.write("<14>my-app: job finished", eol="")
```

!!! note "Proxy"
    UDP is not supported through a proxy. If one is configured, the bot refuses to contact the host, unless `no_proxy=True` is given.


### `TelnetBot`

This bot handles the control sequences of Telnet, so that only the text of the session is read. The `login` method returns whether it succeeded ; its `prompt` argument is a regular expression matching the prompt of the remote shell.

```python
from pybots import TelnetBot

with TelnetBot(ip_address, timeout=10) as bot:
    if bot.login("admin", "password"):
        print(bot.send_receive("uptime", "$ "))
```

Running the same commands on several devices, whose prompt is the name of the device followed by `#`:

```python
import re
from pybots import TelnetBot

PROMPT = re.compile(r"^\S+# ?$", re.M)

for host in ["switch1.example.com", "switch2.example.com"]:
    with TelnetBot(host, timeout=10) as bot:
        if not bot.login("admin", "password", prompt=r"\S+# ?$"):
            print("Cannot log in to", host)
            continue
        for command in ["show version", "show vlan"]:
            bot.write(command)
            print(bot.read_until(PROMPT, limit=100))
```

Using a service that does not require to log in:

```python
from pybots import TelnetBot

with TelnetBot("server.example.com", 2323, timeout=5) as bot:
    print(bot.read_until("> "))
    print(bot.send_receive("help", "> "))
```


### `ProcessBot`

This bot interacts with a local program through its standard input and output, with the same methods as the `TCPBot`. The command is a string or a list of arguments and is **not** interpreted by a shell. The options of `subprocess.Popen` are accepted too, e.g. `cwd` or `env`.

```python
from pybots import ProcessBot

with ProcessBot("bc -q", timeout=10) as bot:
    print(bot.send_receive("6 * 7"))
```

Giving a whole input to a program, then reading its output until the end:

```python
from pybots import ProcessBot

with ProcessBot(["sort", "-u"], timeout=10) as bot:
    bot.write("pear\napple\npear")
    bot.send_eof()
    while True:
        line = bot.read_until("\n")
        if line == "":
            break
        print(line.strip())
print("Exit code:", bot.returncode)
```

Testing a local program before attacking the remote service that runs it, with the same code for both:

```python
import os
from pybots import ProcessBot, TCPBot

class RemoteChallenge(TCPBot):
    def preamble(self):
        pass

def solve(bot):
    bot.read_until("Name: ")
    return bot.send_receive("A" * 64)

if os.environ.get("REMOTE"):
    with RemoteChallenge("challenge.example.com", 1337) as bot:
        print(solve(bot))
else:
    with ProcessBot("./challenge", timeout=5, cwd="/tmp/challenge") as bot:
        print(solve(bot))
```

`send_eof` closes the input, for the programs that wait for its end, and `returncode` holds the exit code. The process is stopped while exiting the context. This bot is not supported on Windows.

!!! note "No output ?"
    Many programs do not write their output immediately when it is not a terminal. This can often be changed, e.g. with `python -u` or `stdbuf -oL [command]`.


### `FTPBot`

This bot exchanges files with an FTP server, by default as an anonymous user.

```python
from pybots import FTPBot

with FTPBot("ftp.example.com", username="user", password="password", tls=True) as bot:
    print(bot.list("/pub"))
    bot.download("/pub/README")
    bot.upload("report.pdf", "/incoming/report.pdf")
```

**Method** | **Description**
--- | ---
`list(path)` | List the names of the files in a directory
`download(path, filename)` | Download a file ; an existing file is only replaced if the download succeeds
`get(path)` | Get the content of a file, as bytes
`upload(filename, path)` | Upload a file
`delete(path)` | Delete a file
`cwd(path)` | Change the current directory
`command(command)` | Send a raw command, e.g. `SITE HELP`

These methods return `None` and log a warning if they fail. The other features of `ftplib` are available through the `ftp` attribute.

Downloading all the text files of a directory from a public server:

```python
import os
from pybots import FTPBot

os.makedirs("docs", exist_ok=True)
with FTPBot("ftp.example.com") as bot:
    bot.cwd("/pub/docs")
    for name in bot.list() or []:
        if name.endswith(".txt"):
            bot.download(name, os.path.join("docs", os.path.basename(name)))
```

Reading a file without saving it, then replacing it if needed:

```python
from pybots import FTPBot

with FTPBot("ftp.example.com", username="user", password="password", tls=True) as bot:
    content = bot.get("/www/version.txt")
    if content is not None and content.decode().strip() != "2.0":
        bot.upload("version.txt", "/www/version.txt")
        print(bot.ftp.size("/www/version.txt"), "bytes sent")
```


### `SMTPBot`

This bot sends emails with text or HTML content, attachments and multiple recipients. `sendmail` returns the list of the recipients accepted by the server, or `None` if the sending failed.

```python
from pybots import SMTPBot

with SMTPBot("smtp.example.com", security="starttls", auth=("me@example.com", "password")) as bot:
    bot.sendmail("you@example.com", "Report", "See the attachment.", "report.pdf", cc=["boss@example.com"])
```

`security` is `None` (port 25 by default), `"starttls"` (587) or `"ssl"` (465). If the credentials are not an email address, `sender` must be given to `sendmail`. For sending an email from another bot, see [`SendMailMixin`](#mixins).

Sending an HTML email to several recipients and checking which ones were refused. The address in `bcc` is not visible to the other recipients:

```python
from pybots import SMTPBot

to = ["alice@example.com", "bob@example.com"]
with SMTPBot("smtp.example.com", security="ssl", auth=("me@example.com", "password")) as bot:
    accepted = bot.sendmail(to, "Newsletter", "<h1>News</h1><p>...</p>", bcc="archive@example.com", html=True)
    for address in to:
        if address not in (accepted or []):
            print(address, "was refused")
```

Sending personalized emails in a single session, through a local server that does not require credentials:

```python
from pybots import SMTPBot

results = {'alice@example.com': 18, 'bob@example.com': 15}
with SMTPBot("localhost") as bot:
    for address, score in results.items():
        bot.sendmail(address, "Your result", "You got {}/20.".format(score), sender="exam@example.com")
```

!!! note "Certificates"
    `FTPBot` and `SMTPBot` always verify the certificate of the server when using TLS. For a private one, use `verify` with the path to the certificates to be trusted, or `verify=False` to disable the verification. Both bots, as well as `TelnetBot`, use the same proxy settings as the [`SocketBot`](#socketbot).

-----

## Mixins

These classes add features to a bot. They must come before the bot in the list of parent classes.

**Name** | **Applicable to** | **Description**
--- | --- | ---
`BulkDownloadMixin` | `WebBot` | `bulk_download(*urls, from_file=..., dest=...)` downloads a list of resources to a folder, without overwriting the existing files (e.g. `a.txt`, then `a-2.txt`)
`CrawlerMixin` | `WebBot` | `crawl(url, max_pages=...)` requests the pages of a website by following its links (on the same host)
`PublicHTTPProxyMixin` | `WebBot` | `set_public_proxy(proxy, country=...)` uses a given or a public HTTP proxy
`PublicSocksProxyMixin` | `SocketBot` | `set_public_proxy(country=...)` uses a public Socks proxy
`SendMailMixin` | `SocketBot`, `WebBot` | `send_mail(body, *attachments, **{'from': ..., 'to': ..., 'mailserver': ...})` sends an email in HTML through an [`SMTPBot`](#smtpbot). The options `subject`, `auth` and `security` (`unencrypted`, `starttls` or `ssl`) are also accepted and `mailserver` can include the port, as `(host, port)`. The options are remembered for the next emails of the same bot.

```python
from pybots import CrawlerMixin, HTTPBot

class Crawler(CrawlerMixin, HTTPBot):
    pass

with Crawler("http://example.com") as bot:
    print(bot.crawl(max_pages=10))
```

Downloading a list of files and sending an email when this is done, by combining two mixins:

```python
from pybots import BulkDownloadMixin, HTTPBot, SendMailMixin

class Downloader(BulkDownloadMixin, SendMailMixin, HTTPBot):
    pass

with Downloader("https://www.example.com") as bot:
    bot.bulk_download("/files/a.pdf", "/files/b.pdf", dest="downloads")
    bot.send_mail("<p>Download finished</p>", **{'from': "bot@example.com", 'to': "me@example.com",
                                                 'subject': "Downloads", 'mailserver': "smtp.example.com"})
```

Contacting a website through a public proxy:

```python
from pybots import HTTPBot, PublicHTTPProxyMixin

class ProxyBot(PublicHTTPProxyMixin, HTTPBot):
    pass

with ProxyBot("https://www.example.com") as bot:
    bot.set_public_proxy(country="BE")
    bot.get("/")
```

!!! warning "Public proxies"
    Their owners are unknown and can read or alter what is not encrypted. Never send credentials through them.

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

-----

## Helper functions

These functions are available in `pybots.core.utils`.

**Name** | **Description**
--- | ---
`get_my_public_ip(source=None, only_https=False, proxy=None)` | Get the own public IP address, from a random source by default
`get_my_public_ip_sources()` | List the available sources for the public IP address
`find_public_http_proxy(country=None)`, `find_public_socks_proxy(country=None)` | Get the URL of a random public proxy, or `None`
`find_public_http_proxies_list(country=None)`, `find_public_socks_proxies_list(country=None)` | Get the URL's of all the public proxies found
`get_public_http_proxies_sources()`, `get_public_socks_proxies_sources()` | List the available sources for the public proxies
`get_clearance(url, driver="firefox", timeout=30)` | Open a page protected by Cloudflare with a headless browser and return its cookies and User-Agent (requires `selenium`)

```python
from pybots.core.utils import find_public_http_proxy, get_my_public_ip

print(get_my_public_ip(only_https=True))
proxy = find_public_http_proxy(country="Belgium")
if proxy is not None:
    print(get_my_public_ip(proxy=proxy))
```
