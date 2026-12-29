<p align="center" id="top"><img src="https://github.com/dhondta/python-pybots/raw/main/docs/pages/img/logo.png"></p>
<h1 align="center">PyBots <a href="https://twitter.com/intent/tweet?text=PyBots%20-%20Devkit%20for%20quickly%20creating%20client%20bots%20for%20remote%20communications.%0D%0APython%20library%20for%20writing%20client%20bots%20relying%20on%20common%20protocols%20(HTTP,%20JSON,%20IRC,%20...).%0D%0Ahttps%3a%2f%2fgithub%2ecom%2fdhondta%2fpython-pybots%0D%0A&hashtags=python,programming,devkit,bot,client,cli,http,tcp,ctftools"><img src="https://img.shields.io/badge/Tweet--lightgrey?logo=twitter&style=social" alt="Tweet" height="20"/></a></h1>
<h3 align="center">Create your robot clients with Python.</h3>

[![PyPi](https://img.shields.io/pypi/v/pybots.svg)](https://pypi.python.org/pypi/pybots/)
[![Python Versions](https://img.shields.io/pypi/pyversions/pybots.svg)](https://pypi.python.org/pypi/pybots/)
[![Read The Docs](https://readthedocs.org/projects/python-pybots/badge/?version=latest)](https://python-pybots.readthedocs.io/en/latest/?badge=latest)
[![Build Status](https://github.com/dhondta/python-pybots/actions/workflows/python-package.yml/badge.svg)](https://github.com/dhondta/python-pybots/actions/workflows/python-package.yml)
[![Security](https://github.com/dhondta/python-pybots/actions/workflows/security.yml/badge.svg)](https://github.com/dhondta/python-pybots/actions/workflows/security.yml)
[![Coverage Status](https://raw.githubusercontent.com/dhondta/python-pybots/coverage-badge/docs/coverage.svg)](#)
[![License](https://img.shields.io/pypi/l/pybots.svg)](https://pypi.python.org/pypi/pybots/)

Scrape a website, solve a CTF challenge, query an API, drive a program or send an email: PyBots gives you a ready-made client for each of them, always used the same way. You write the logic, the bot handles the connection.

```sh
pip install pybots
```

<p align="center"><img src="https://github.com/dhondta/python-pybots/raw/main/docs/pages/img/demo.svg" alt="A short bot answering the questions of a TCP server" width="800"></p>

* **One interface**: every bot is a context manager that connects, logs and closes properly, even when an error occurs.
* **Many protocols**: HTTP, JSON, TCP, UDP, IRC, Telnet, FTP, SMTP and even local programs.
* **Ready for real networks**: system proxy settings, TLS, timeouts and cookies are handled for you.
* **Security services included**: Shodan, Censys, Have I Been Pwned?, VirusTotal, vulnerabilities, certificates, ransomware, ...
* **Easy to extend**: subclass a bot or add a mixin, e.g. for crawling a website.

PyBots requires Python 3.10 or later. See the [documentation](https://python-pybots.readthedocs.io/en/latest/) for the details.

## :sunglasses: Usage

### Extract data from a Web page

```py
from pybots import HTTPBot

with HTTPBot("https://books.toscrape.com") as bot:
    bot.get("/catalogue/category/books/travel_2/index.html")
    for book in bot.soup.select(".product_pod")[:3]:
        print(book.select_one(".price_color").text, book.h3.a['title'])
```

```
£45.17 It's Only the Himalayas
£49.43 Full Moon over Noah’s Ark: An Odyssey to Mount Ararat and Beyond
£48.87 See America: A Celebration of Our National Parks & Treasured Sites
```

### Query a JSON API

```py
from pybots import JSONBot

with JSONBot("https://pypi.org") as bot:
    for package in ["requests", "beautifulsoup4"]:
        info = bot.get("/pypi/{}/json".format(package)).json['info']
        print(info['name'], info['version'], "-", info['summary'])
```

```
requests 2.34.2 - Python HTTP for Humans.
beautifulsoup4 4.15.0 - Screen-scraping library
```

### Check whether passwords have leaked

Only the first characters of the hash of each password are sent.

```py
from pybots import PwnedPasswordsBot

with PwnedPasswordsBot() as bot:
    counts = bot.counts("123456", "correct horse battery staple", "xK9#vQ2!pLm7@wRz")
    for password, count in counts.items():
        print("{:<30} seen {} times".format(password, count))
```

```
123456                         seen 210463629 times
correct horse battery staple   seen 391 times
xK9#vQ2!pLm7@wRz               seen 0 times
```

### Interact with a program

```py
from pybots import ProcessBot

with ProcessBot("bc -l", timeout=5) as bot:
    print(bot.send_receive("scale=20; 4*a(1)").strip())
```

```
3.14159265358979323844
```

### Send an email

```py
from pybots import SMTPBot

credentials = ("me@example.com", "password")
with SMTPBot("smtp.example.com", security="starttls", auth=credentials) as bot:
    to = ["you@example.com", "boss@example.com"]
    bot.sendmail(to, "Report", "See the attachment.", "report.pdf")
```

### Create your own bot

```py
from pybots import HTTPBot

class QuotesBot(HTTPBot):
    def __init__(self, **kwargs):
        super().__init__("https://quotes.toscrape.com", **kwargs)

    def by_tag(self, tag):
        self.get("/tag/{}/".format(tag))
        return [quote.text for quote in self.soup.select(".quote .text")]

with QuotesBot(verbose=True) as bot:  # verbose=True shows each request and response
    print(bot.by_tag("humor")[1])
```

More examples: [complete scripts](https://python-pybots.readthedocs.io/en/latest/examples/recipes.html) (website monitoring, CSV export, data breach report, backup of network devices, ...) and [each bot in detail](https://python-pybots.readthedocs.io/en/latest/core.html).

> **Proxy**: the bots use the proxy settings of the system. Add `no_proxy=True` to ignore them, e.g. for a host of the local network.

## :ghost: Supported Bots

### Generic Purpose

All the following bots use the same interface providing uniformized logging.

**Name** |  **Description**
:----------:|---------------------------------------------------------------
[`FTPBot`](https://python-pybots.readthedocs.io/en/latest/core.html#ftpbot) | For exchanging files with an FTP(S) server
[`HTTPBot`](https://python-pybots.readthedocs.io/en/latest/core.html#httpbot) | For browsing and parsing a Web page with BeautifulSoup
[`IRCBot`](https://python-pybots.readthedocs.io/en/latest/core.html#ircbot) | For connecting to an IRC server on a given channel with a given nickname
[`JSONBot`](https://python-pybots.readthedocs.io/en/latest/core.html#jsonbot) | For dealing with a JSON API
[`ProcessBot`](https://python-pybots.readthedocs.io/en/latest/core.html#processbot) | For interacting with a local program
[`SMTPBot`](https://python-pybots.readthedocs.io/en/latest/core.html#smtpbot) | For sending emails
[`TCPBot`](https://python-pybots.readthedocs.io/en/latest/core.html#tcpbot) | For opening a TCP socket
[`TelnetBot`](https://python-pybots.readthedocs.io/en/latest/core.html#telnetbot) | For opening a Telnet session
[`UDPBot`](https://python-pybots.readthedocs.io/en/latest/core.html#udpbot) | For exchanging UDP datagrams


### CTF Platforms

Each of these bots is aimed to parse inputs from a challenge and to send the answer computed in the context of the bot to the target website for retrieving the flag.

**Name** |  **Description**
:----------:|---------------------------------------------------------------
[`RingZer0Bot`](https://python-pybots.readthedocs.io/en/latest/bots.html#ringzer0bot) | Web bot for all kinds of challenges
[`RootMeIRCBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#rootmeircbot) | IRC bot for programming challenges
[`ZSISBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#zsisbot) | Web bot for programming challenges (website offline)


### Security Services

These bots are built upon an API layer that defines corresponding interfaces to the online services' functionalities as described in their documentation. The bots implement common operations that may involve multiple calls to the online services' API.

**Name** |  **Description**
:----------:|---------------------------------------------------------------
[`AbuseCHBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#abusechbot) | JSON bot that checks whether hosts are linked to malware (URLhaus and ThreatFox)
[`CensysBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#censysbot) | JSON bot that checks for IP's and domains (Censys Platform)
[`CertSpotterBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#certspotterbot) | JSON bot that lists the certificates and host names of domains
[`DNSDBBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#dnsdbbot) | JSON bot that lists the current and past host names of domains and IP's
`GhostProjectBot` | Web bot that checks for emails (disabled ; the service has become paid)
[`GreyNoiseBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#greynoisebot) | JSON bot that tells which addresses scan the Internet
[`HaveIBeenPwnedBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#haveibeenpwnedbot) | JSON bot that checks for emails and domains ; see also `PwnedPasswordsBot` for the passwords
`HaveIBeenSoldBot` | JSON bot that checks for emails (disabled ; the service has been discontinued)
[`HunterBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#hunterbot) | JSON bot that lists the public email addresses of domains
[`IntelXBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#intelxbot) | JSON bot that searches the leaks, the pastes and the darknet
[`InternetDBBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#internetdbbot) | JSON bot that gets the open ports and vulnerabilities of IP's, without API key
[`LeakIXBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#leakixbot) | JSON bot that gets the exposed services and leaks of hosts and domains
[`LookalikeBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#lookalikebot) | Bot that finds the registered domains imitating yours (requires `dnstwist`)
[`NetlasBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#netlasbot) | JSON bot that gets the open ports and software of hosts
`NuclearLeaksBot` | Web bot that checks for emails and domains (website offline)
[`PulsediveBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#pulsedivebot) | JSON bot that rates the risk of IP's, domains and URL's
[`RansomwareLiveBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#ransomwarelivebot) | JSON bot that checks for organizations among the victims of ransomware
[`SecurityTrailsBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#securitytrailsbot) | JSON bot that lists the host names of domains and the past addresses of hosts
[`ShodanBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#shodanbot) | JSON bot that checks for IP's
[`VulnBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#vulnbot) | JSON bot that sorts vulnerabilities by actual risk (KEV, EPSS, CVSS)
[`ZoomEyeBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#zoomeyebot) | JSON bot that gets the open ports and software of hosts

### Utility Services

**Name** |  **Description**
:----------:|---------------------------------------------------------------
[`GitRecoveryBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#gitrecoverybot) | Web bot that can retrieve a Git repository
[`PostBinBot`](https://python-pybots.readthedocs.io/en/latest/bots.html#postbinbot) | Web bot that can perform Bin operations

### API Clients

These classes have no dedicated bot but can be used the same way, as context managers.

**Name** |  **Description**
:----------:|---------------------------------------------------------------
CIRT.net, DataRecovery, PasswordsDatabase, RouterPasswords | For searching for default credentials
CVEDB, EPSS, KEV, NVD, OSV | For getting information about vulnerabilities (see also `VulnBot`)
DeHashed | For searching for leaked accounts (API v2, requires an API key)
PublicWWW | For searching the source code of websites (requires a paid plan)
Shodan (streaming) | For receiving the banners while they are collected
VirusTotal | For scanning files and URL's and getting their reports (API v2, requires an API key)
WiGLE | For searching for wireless networks (requires an API token)

### Mixins

Features can be added to the bots by inheriting from mixins: crawling a website, downloading a list of resources, sending an email or using a public proxy (see the [documentation](https://python-pybots.readthedocs.io/en/latest/core.html#mixins)).

## :mag: Examples

### Real-Life Projects

* [Bots Scheduler](https://github.com/dhondta/bots-scheduler/) (uses [`ShodanBot`](https://github.com/dhondta/python-pybots/blob/main/src/pybots/bots/security/shodan.py), [`HaveIBeenPwnedBot`](https://github.com/dhondta/python-pybots/blob/main/src/pybots/bots/security/haveibeenpwned.py), [`GhostProjectBot`](https://github.com/dhondta/python-pybots/blob/main/src/pybots/bots/security/ghostproject.py) and a few others)

### CTF

* [Hackvent 2017 (Day 06 & 10)](https://github.com/dhondta/python-pybots/blob/main/docs/pages/examples/hackvent-2017.md)
* [RingZer0 / Coding (13 & 17)](https://github.com/dhondta/python-pybots/blob/main/docs/pages/examples/ringzer0.md)
* [Root-Me / Programming](https://github.com/dhondta/python-pybots/blob/main/docs/pages/examples/rootme.md)

## :white_check_mark: Tests

```sh
pip install -e .
pip install pytest pytest-cov jmespath jsonpath yaql
pytest --cov=pybots
```

The tests only use local servers and need neither an Internet connection nor API keys. See [Contributing](https://python-pybots.readthedocs.io/en/latest/contributing.html).


<p align="center"><a href="#top"><img src="https://img.shields.io/badge/Back%20to%20top--lightgrey?style=social" alt="Back to top" height="20"/></a></p>
