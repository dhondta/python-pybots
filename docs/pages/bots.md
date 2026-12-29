# Available bots

## Security Web service bots

These bots add bulk operations to the related [API classes](apis.md).

**Question** | **Bots** | **Credentials**
--- | --- | ---
Which ports are open on my hosts? | [`InternetDBBot`](#internetdbbot), [`NetlasBot`](#netlasbot), [`ShodanBot`](#shodanbot), [`CensysBot`](#censysbot), [`LeakIXBot`](#leakixbot), [`ZoomEyeBot`](#zoomeyebot) | None for the first two
Which vulnerabilities do I have to fix first? | [`VulnBot`](#vulnbot) | None
Which certificates and subdomains exist for my domains? | [`CertSpotterBot`](#certspotterbot), [`DNSDBBot`](#dnsdbbot), [`SecurityTrailsBot`](#securitytrailsbot) | None for the first one
Which domains imitate mine? | [`LookalikeBot`](#lookalikebot) | None
Were my accounts or passwords leaked? | [`HaveIBeenPwnedBot`](#haveibeenpwnedbot), [`PwnedPasswordsBot`](#pwnedpasswordsbot), [`IntelXBot`](#intelxbot) | None, except for searching by account and for the last one
Are my hosts compromised? | [`AbuseCHBot`](#abusechbot), [`GreyNoiseBot`](#greynoisebot), [`PulsediveBot`](#pulsedivebot) | Free key for the first one
Which email addresses of my domains are public? | [`HunterBot`](#hunterbot) | API key
Are my suppliers victims of ransomware? | [`RansomwareLiveBot`](#ransomwarelivebot) | None

The files hold one item per line ; the bots added since version 2.3.0 ignore the lines starting with `#`. When some items of a list cannot be checked, these bots still return the other ones: see the log messages and the `errors` attribute.

### `AbuseCHBot`

This bot checks whether hosts are linked to malware, using both [URLhaus](https://urlhaus.abuse.ch) and [ThreatFox](https://threatfox.abuse.ch). It requires a free [Auth-Key](https://auth.abuse.ch). Only the hosts that are listed are returned.

**Method** | **Description**
--- | ---
`hosts_from_list(*hosts)`, `hosts_from_file(path)` | Get the malicious URL's (`urls`) and the indicators of compromise (`iocs`) of IP addresses, host names or domains

```python
from pybots import AbuseCHBot

with AbuseCHBot("my-auth-key") as bot:
    for host, found in bot.hosts_from_list("example.com", "192.0.2.1").items():
        print(host, len(found['urls']), "malicious URL's", [i['malware_printable'] for i in found['iocs']])
```

### `CensysBot`

This bot uses the API of the [Censys Platform](https://docs.censys.com/reference/get-started). It requires a personal access token and, for a paid account, the identifier of the organization.

**Method** | **Description**
--- | ---
`hosts_from_ip(*ips, limit=256)`, `hosts_from_ips_file(path)` | Get the open ports and the country of IP addresses or networks
`hosts_from_certificate(*domains, expired=True)`, `hosts_from_domains_file(path)` | List the host names of domains, from their certificates (paid accounts only)

```python
from pybots import CensysBot

with CensysBot("my-token") as bot:
    for ip, host in bot.hosts_from_ip("1.1.1.1", "192.0.2.0/28").items():
        print(ip, host['Country'], host['Ports'])
```

!!! warning "Credits"

    Each address consumes credits, hence the limit on the size of the networks. The free accounts cannot use the search, on which `hosts_from_certificate` relies ; [`CertSpotterBot`](#certspotterbot) provides a similar feature for free.

!!! note "Change since version 2.3.0"

    Censys has retired the API v1, which used an identifier and a secret. These are now replaced by the token.

### `CertSpotterBot`

This bot searches the Certificate Transparency logs through [Cert Spotter](https://sslmate.com/certspotter/) for the certificates issued for your domains. The API key is optional ; without it, the requests are limited to 10 per minute and 100 per hour.

**Method** | **Description**
--- | ---
`certificates_from_list(*domains, days=None)`, `certificates_from_file(path, days=None)` | List the unexpired certificates, possibly only those of the last days
`names_from_list(*domains)`, `names_from_file(path)` | List the host names found in the unexpired certificates

```python
from pybots import CertSpotterBot

with CertSpotterBot() as bot:
    # certificates issued during the last week
    for domain, certificates in bot.certificates_from_list("example.com", days=7).items():
        for c in certificates:
            print(domain, c['not_before'], c['issuer'], c['names'])
    # subdomains
    print(bot.names_from_list("example.com"))
```

### `DNSDBBot`

This bot lists the current and past host names of domains and addresses from [DNSDB](https://docs.domaintools.com/api/dnsdb/), a database of observed DNS records. It requires an API key.

**Method** | **Description**
--- | ---
`names_from_list(*domains, days=None, limit=1000)`, `names_from_file(path)` | List the host names of domains
`names_from_ips(*ips, days=None, limit=1000)`, `names_from_ips_file(path)` | List the host names that point, or have pointed, to IP addresses or networks

```python
from pybots import DNSDBBot

with DNSDBBot("my-api-key") as bot:
    for ip, names in bot.names_from_ips("192.0.2.0/24", days=90).items():
        print(ip, names)
```

Each domain, address or network consumes one request of the quota.

### `GreyNoiseBot`

This bot tells which addresses were seen scanning the Internet by [GreyNoise](https://www.greynoise.io), which is a sign of compromise when these are yours. The API key is optional.

```python
from pybots import GreyNoiseBot

with GreyNoiseBot() as bot:
    for ip, info in bot.scanners_from_list("192.0.2.1", "192.0.2.2").items():
        print(ip, info['classification'], info['last_seen'])
    print("Not checked:", bot.errors)
```

`scanners_from_file(path)` does the same from a file.

!!! warning "Quota"

    Only a few dozen searches per week are free. When the quota is reached, the bot stops and the remaining addresses are listed in `bot.errors`.

### `HaveIBeenPwnedBot`

This bot gets the breaches per domain, from a list of email addresses or domains.

```python
with HaveIBeenPwnedBot() as bot:
    breaches = bot.breaches_from_list("user@example.com", "example.org")
    breaches = bot.breaches_from_file("emails.txt")
```

Displaying what was disclosed in the breaches of each domain. No API key is required for this:

```python
from pybots import HaveIBeenPwnedBot

with HaveIBeenPwnedBot() as bot:
    for domain, breaches in bot.breaches_from_list("example.com", "example.org").items():
        for breach in breaches:
            print(domain, breach['BreachDate'], breach['Name'], ", ".join(breach['DataClasses']))
```

Searching for the breaches of a given account, which requires an API key:

```python
from pybots import HaveIBeenPwnedBot

with HaveIBeenPwnedBot("my-api-key", app="my-app") as bot:
    for breach in bot.breachedaccount("user@example.com"):
        print(breach['Name'])
```

### `PwnedPasswordsBot`

This bot returns the passwords that appear in known breaches.

```python
with PwnedPasswordsBot() as bot:
    pwned = bot.check_from_list("password", "a much better password")
```

Checking the passwords of a file (one per line), or getting how many times some passwords were seen:

```python
from pybots import PwnedPasswordsBot

with PwnedPasswordsBot() as bot:
    print(len(bot.check_from_file("passwords.txt")), "passwords must be changed")
    for password, count in bot.counts("123456", "a much better password").items():
        print(password, count)
```

### `HunterBot`

This bot lists the email addresses of domains that are public according to [Hunter](https://hunter.io), with the pages where these were found. It requires an API key ; the free accounts are limited to 10 addresses per domain.

```python
from pybots import HunterBot

with HunterBot("my-api-key") as bot:
    for domain, emails in bot.emails_from_list("example.com", limit=10).items():
        for e in emails:
            print(e['Email'], e['Name'], e['Position'], e['Sources'])
```

`emails_from_file(path)` does the same from a file.

### `IntelXBot`

This bot searches for the leaks, the pastes and the pages of the darknet that mention your domains, email or IP addresses, using [Intelligence X](https://intelx.io). It requires an API key (see [`IntelXAPI`](apis.md#intelxapi) for the API URL).

```python
from pybots import IntelXBot

with IntelXBot("my-api-key") as bot:
    for term, documents in bot.documents_from_list("example.com", "user@example.com", limit=20).items():
        for d in documents:
            print(term, d['Date'], d['Bucket'], d['Name'], d['Link'])
```

`documents_from_file(path)` does the same from a file. `buckets=["pastes", "leaks"]` restricts the search to some categories.

### `InternetDBBot`

This bot gets the open ports and the known vulnerabilities of hosts from [InternetDB](https://internetdb.shodan.io), the free database of Shodan. It requires no API key and is free for non-commercial use. The data is updated weekly.

```python
from pybots import InternetDBBot

with InternetDBBot() as bot:
    for ip, host in bot.hosts_from_list("1.1.1.1", "192.0.2.0/28").items():
        print(ip, host['ports'], host['hostnames'], host['vulns'])
```

`hosts_from_file(path)` does the same from a file.

### `LeakIXBot`

This bot gets the exposed services and the leaks of hosts and domains from [LeakIX](https://leakix.net). It requires a free API key.

**Method** | **Description**
--- | ---
`hosts_from_list(*ips)`, `hosts_from_file(path)` | Get the `services` and `leaks` of IP addresses or networks
`domains_from_list(*domains)`, `domains_from_file(path)` | Get the `services` and `leaks` of domains

```python
from pybots import LeakIXBot

with LeakIXBot("my-api-key") as bot:
    for domain, found in bot.domains_from_list("example.com").items():
        print(domain, len(found['services']), "services,", len(found['leaks']), "leaks")
```

### `LookalikeBot`

This bot finds the registered domains that look like yours, for instance those used for phishing. It relies on [`dnstwist`](https://github.com/elceef/dnstwist), which has to be installed with `pip install pybots[lookalike]`, and only makes DNS lookups.

```python
from pybots import LookalikeBot

with LookalikeBot(threads=16) as bot:
    for domain, lookalikes in bot.lookalikes_from_list("example.com", fuzzers=["omission", "homoglyph"]).items():
        for d in lookalikes:
            print(domain, "->", d['domain'], d.get('dns_a'), d.get('dns_mx'))
```

`lookalikes_from_file(path)` does the same from a file. By default, all the algorithms (*fuzzers*) are used, which can take several minutes per domain.

### `NetlasBot`

This bot gets the open ports, software and organization of hosts from [Netlas](https://netlas.io). The API key is optional, but the anonymous requests are more limited. The free accounts are limited to 50 requests per day, for non-commercial use.

```python
from pybots import NetlasBot

with NetlasBot("my-api-key") as bot:
    for host, info in bot.hosts_from_list("1.1.1.1", "example.com").items():
        print(host, info['Organization'], info['Ports'], info['Software'])
```

`hosts_from_file(path)` does the same from a file.

### `PulsediveBot`

This bot gets the risk of IP addresses, domains and URL's according to [Pulsedive](https://pulsedive.com), with the related threats and feeds. The API key is optional, but the anonymous requests are more limited.

```python
from pybots import PulsediveBot

with PulsediveBot() as bot:
    for indicator, info in bot.risks_from_list("192.0.2.1", "example.com", minimum="medium").items():
        print(indicator, info['Risk'], info['Factors'], info['Threats'])
```

`risks_from_file(path)` does the same from a file. Only the indicators whose risk is at least `minimum` (`low` by default) are returned.

### `RansomwareLiveBot`

This bot checks whether organizations, such as yours or your suppliers, are listed as victims by the ransomware groups, according to [Ransomware.live](https://www.ransomware.live). It requires no API key.

**Method** | **Description**
--- | ---
`recent_victims(*names)` | Look for names or domains among the last 100 victims, with a single request
`victims_from_list(*names)`, `victims_from_file(path)` | Search for names or domains among all the victims, which takes one minute per name because of the rate limit

```python
from pybots import RansomwareLiveBot

with RansomwareLiveBot() as bot:
    for name, victims in bot.recent_victims("ACME", "example.com").items():
        for v in victims:
            print(name, v['victim'], v['group'], v['attackdate'])
```

!!! warning "Personal use only"

    The API used by this bot is not intended for corporate or business use.

### `SecurityTrailsBot`

This bot lists the host names of domains and the past addresses of hosts from [SecurityTrails](https://securitytrails.com). It requires an API key.

**Method** | **Description**
--- | ---
`names_from_list(*domains)`, `names_from_file(path)` | List the host names of domains
`addresses_from_list(*hosts)`, `addresses_from_file(path)` | List the current and past IPv4 addresses of hosts

```python
from pybots import SecurityTrailsBot

with SecurityTrailsBot("my-api-key") as bot:
    for host, addresses in bot.addresses_from_list("www.example.com").items():
        for a in addresses:
            print(host, a['IP'], a['First seen'], a['Last seen'], a['Organizations'])
```

### `ShodanBot`

This bot summarizes the services of a list of IP addresses or networks.

```python
with ShodanBot(api_key) as bot:
    hosts = bot.hosts_from_list("1.1.1.1", "192.0.2.0/24")
```

Displaying the services of the addresses listed in a file (one address or network per line):

```python
from pybots import ShodanBot

with ShodanBot("my-api-key") as bot:
    for ip, host in bot.hosts_from_file("ips.txt").items():
        print(ip, host['Organization'], host['Location'])
        for service in host['Services']:
            print("  ", service['Port'], service['Name'])
```

The calls of the [`ShodanAPI`](apis.md#shodanapi) can be used with the same bot:

```python
from pybots import ShodanBot

with ShodanBot("my-api-key") as bot:
    print("Remaining credits:", bot.info()['query_credits'])
    addresses = bot.dns.resolve("www.example.com", "mail.example.com")
    hosts = bot.hosts_from_list(*addresses.values())
```

Only the first page of results is requested for each IP address or network. A warning is logged if there are more.

### `VulnBot`

This bot sorts vulnerabilities by actual risk: first those known to be exploited, especially by ransomware groups (from the [CISA](https://www.cisa.gov/known-exploited-vulnerabilities-catalog)), then by probability of exploitation ([EPSS](https://www.first.org/epss/)), then by severity (CVSS score from the [NVD](https://nvd.nist.gov)). It requires no API key.

**Method** | **Description**
--- | ---
`from_list(*cves, details=True)`, `from_file(path, details=True)` | Sort the given CVE's
`from_packages(*packages, ecosystem="PyPI", details=False)` | Find the vulnerabilities of open source packages with [OSV](https://osv.dev) and sort them
`from_requirements(path, details=False)` | Do the same for the pinned packages of a requirements file

```python
from pybots import VulnBot

with VulnBot() as bot:
    for v in bot.from_list("CVE-2014-0160", "CVE-2021-44228", "CVE-2020-1938"):
        print(v['cve'], "exploited" if v['exploited'] else "", v['epss'], v['cvss'], v['severity'])
```

```
CVE-2021-44228 exploited 0.99999 10.0 CRITICAL
CVE-2014-0160 exploited 0.99999 7.5 HIGH
CVE-2020-1938 exploited 0.99261 9.8 CRITICAL
```

Finding what to upgrade first in a project:

```python
from pybots import VulnBot

with VulnBot() as bot:
    for v in bot.from_packages("jinja2==2.4.1", "requests==2.19.0"):
        for package, fixed in v['packages'].items():
            print(v['id'], v['severity'], package, "fixed in", ", ".join(fixed) or "?")
```

Each vulnerability is a dictionary with `id`, `cve`, `exploited`, `ransomware`, `epss`, `cvss`, `severity`, `summary` and `action` (what the CISA requires).

!!! note "Speed"

    `details` gets the CVSS scores from the NVD, one request per vulnerability, limited to 5 per 30 seconds. With a free [API key](https://nvd.nist.gov/developers/request-an-api-key), `VulnBot("my-api-key")` is ten times faster. `details=False` skips this step.

    When a service does not respond, the other ones are still used and `bot.errors` tells what is missing.

### `ZoomEyeBot`

This bot gets the open ports, software, host names and country of hosts from [ZoomEye](https://www.zoomeye.ai). It requires an API key and the results consume points.

```python
from pybots import ZoomEyeBot

with ZoomEyeBot("my-api-key") as bot:
    for ip, host in bot.hosts_from_list("192.0.2.0/28").items():
        print(ip, host['Country'], host['Ports'], host['Software'])
```

`hosts_from_file(path)` does the same from a file.

### Unavailable services

`GhostProjectBot`, `HaveIBeenSoldBot` and `NuclearLeaksBot` are kept but the related services are not available anymore (see [the API's](apis.md#data-breaches)). The first two cannot be instantiated ; the requests of the last one fail.

## Utility bots

### `GitRecoveryBot`

This bot recovers a repository from a website that exposes its `.git` folder. It works in the current directory, which must not already be a Git repository.

```python
with GitRecoveryBot("http://www.example.com/") as bot:
    bot.checkout("main")
```

Recovering a repository to a new folder, then looking at its history with Git:

```python
import os
import subprocess
from pybots import GitRecoveryBot

os.makedirs("recovered")
os.chdir("recovered")
with GitRecoveryBot("http://www.example.com/") as bot:
    bot.checkout("master")
subprocess.run(["git", "log", "--stat"])
```

It downloads the history (commits and their root tree) and all the files of the last revision of the branch. If some objects are missing on the remote host, the other files are still recovered. The bot can be executed again in the same directory: only what is missing is then requested.

!!! note "Packed repositories"
    Only loose objects are supported, not those that Git has grouped into packs (`.git/objects/pack`).

!!! warning "Untrusted repositories"
    The configuration of a repository can make Git execute commands. The one of the remote host is thus saved to `.git/config.remote` and is not used. Review it, as well as the hooks, before using them.

### `PostBinBot`

This bot manages bins on [PostBin](https://www.postb.in), that is, URL's collecting the requests that they receive.

```python
with PostBinBot(clean=True) as bot:
    b = bot.create()
    # send something to b.url
    request = b.pop()
```

**Method** | **Description**
--- | ---
`create()` | Create a bin
`bin(id)` | Get an existing bin
`pick()` | Get a random bin among those of the bot
`pop(id)`, `delete(id)` | Remove a bin
`clear()` | Remove all the bins of the bot ; this is done when closing it if `clean=True` is given

A bin has the attributes `id`, `url`, `created`, `expires` and `expired`. Its `pop` method gets and removes the oldest request, or returns `None` if there is none, and `request(id)` gets a given one.

Waiting for a callback, e.g. for testing a webhook:

```python
import time
from pybots import PostBinBot

with PostBinBot(clean=True) as bot:
    b = bot.create()
    print("Send your requests to", b.url)
    for _ in range(60):
        request = b.pop()
        if request is not None:
            print(request.method, request.headers, request.body)
            break
        time.sleep(1)
```

## CTF bots

### `RingZer0Bot`

This bot realizes, using the `HTTPBot` class, the following steps for communicating with the related CTF website:

While entering bot's context:

- Set the given cookie for further communications
- Get the challenge page based on the input `cid` (Challenge ID)
- Parse the challenge page for the CSRF token
- Parse the challenge page for challenge inputs (attached in the `inputs` attribute as a dictionary)
- Execute bot's logics defined by the user (the `answer` attribute must be set at the end of the computation)

While exiting the context:

- Submit user's answer and get the related response (where the flag is displayed)
- Parse the response for getting the flag
- Submit the flag for earning the points

```python
with RingZer0Bot(1, "session_cookie") as bot:
    # this binds relevant inputs for challenge #1
    # process bot.inputs
    # set the 'answer' attribute
    ...
```

`bot.inputs` holds the messages as bytes, by title, and the path to the image, if any, in `bot.inputs['IMAGE']`. The attached files are downloaded to the current directory and their names are in `bot.downloads`. Without cookie as an argument, it is read from a file named `.cookie`, which avoids writing it in the script:

```python
from pybots import RingZer0Bot

with RingZer0Bot(13) as bot:
    for title, content in bot.inputs.items():
        print(title, content)
    bot.answer = "..."  # computed from bot.inputs
print("Flag:", bot.flag)
```

See also [these examples](examples/ringzer0.md).

### `RootMeIRCBot`

This bot realizes, using the `IRCBot` class, the following steps for communicating with the related CTF website:

While initializing:

- Connect to `irc.root-me.org` on channel `#root-me_challenge` using the input nickname

While entering bot's context:

- Read data on the IRC channel up to a server-related pattern
- Send a server-formatted private message to Candy bot for getting the challenge input
- Parse the challenge input for making the `inputs` attribute

While leaving the context:

- Send a server-formatted private message to Candy bot with the challenge answer
- Read Candy bot's response for getting the flag and display it

```python
with RootMeIRCBot(1, "my_rootme_username") as bot:
    # this binds relevant inputs for challenge #1 in bot.inputs['message']
    # process bot.inputs['message']
    # set the 'answer' attribute
    ...
```

`bot.inputs['message']` is the whole line sent by the IRC server. Displaying the conversation while extracting the numbers of the message:

```python
import re
from pybots import RootMeIRCBot

with RootMeIRCBot(1, "my_rootme_username", disp=True, prefix=True) as bot:
    text = bot.inputs['message'].split(" :", 1)[-1]
    numbers = [int(n) for n in re.findall(r"\d+", text)]
    bot.answer = "..."  # computed from the numbers
print(bot.flag)
```

See also [these examples](examples/rootme.md).

### `ZSISBot`

This bot gets the challenge in `bot.inputs['challenge']` and submits the `answer` attribute while exiting the context. The domain name of the website does not resolve anymore.

```python
from pybots import ZSISBot

with ZSISBot("5_programming_some_challenge", "session_cookie") as bot:
    print(bot.inputs['challenge'])
    bot.answer = "..."  # computed from the challenge
print(bot.flag)
```
