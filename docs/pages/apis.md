# Available API's

Each class is instantiated with its credentials, if any, then used as a context manager. For instance:

```python
from pybots import ShodanAPI

with ShodanAPI("my-api-key") as api:
    print(api.shodan.host("1.1.1.1"))
```

An `APIError` (from `pybots.core.utils.api`) is raised when a service returns an error, does not respond or, for the websites that are parsed, when the layout of the page has changed. A `ValueError` is raised when an argument is not valid ; in this case, nothing is sent.

```python
from pybots import ShodanAPI
from pybots.core.utils.api import APIError

with ShodanAPI("my-api-key") as api:
    try:
        print(api.shodan.host("192.0.2.1"))
    except APIError as e:
        print("Shodan error:", e)
```

The results are kept in a cache for a limited time. A call can be sent again with `force=True`, and `disable_cache=True` disables the cache for the whole instance. The rate limits of the services are enforced by waiting between the requests, unless `disable_time_throttling=True` is given.

## Data breaches

### `DeHashedAPI`

This class implements the API v2 of [DeHashed](https://dehashed.com) (`search`, `search.account`, `search.domain`). Only an API key is required ; the email address of the account is not used anymore.

```python
from pybots import DeHashedAPI

with DeHashedAPI(api_key="my-api-key") as api:
    for entry in api.search.domain("example.com", size=50):
        print(entry.get('email'), entry.get('database_name'))
    print("Remaining credits:", api.balance)
```

### `GhostProjectAPI`

This class is disabled, as [GhostProject](https://ghostproject.fr) has become paid.

### `HaveIBeenPwnedAPI`

This class implements the API of *Have I Been Pwned?* documented at [https://haveibeenpwned.com/API/v3](https://haveibeenpwned.com/API/v3). An API key is only required for searching by account.

**Call** | **Description**
--- | ---
`breaches(domain=None)` | List the breaches, of a given domain if any
`breach(name)` | Get a breach by its name
`dataclasses()` | List the types of data that can be disclosed
`breachedaccount(account, truncate_response=True, domain=None, include_unverified=True)` | List the breaches of an account (API key required)
`pasteaccount(account)` | List the pastes that mention an account (API key required)

```python
from pybots import HaveIBeenPwnedAPI

with HaveIBeenPwnedAPI("my-api-key") as api:
    print(api.breach("Adobe")['PwnCount'])
    for breach in api.breachedaccount("user@example.com", truncate_response=False):
        print(breach['BreachDate'], breach['Title'])
```

### `PwnedPasswordsAPI`

This class implements the API of *Pwned Passwords* (part of *Have I Been Pwned?*). Only the first characters of the hash of the password are sent.

```python
from pybots import PwnedPasswordsAPI

with PwnedPasswordsAPI() as api:
    if api.count("password") > 0:
        print("This password must not be used")
```

### `HaveIBeenSoldAPI`

This class is disabled, as *Have I Been Sold?* has been discontinued. Its domain now belongs to a third party, to which email addresses must not be sent.

### `IntelXAPI`

This class implements the search of [Intelligence X](https://github.com/IntelligenceX/SDK), which archives leaks, pastes and the darknet. It requires an API key, found on the [developer page](https://intelx.io/account?tab=developer) of the account. If this page shows another API URL than `https://2.intelx.io`, give it with `url=...`.

**Call** | **Description**
--- | ---
`search(term, limit=100, buckets=None, date_from=None, date_to=None)` | Search for the documents mentioning an email address, a domain, a URL, an IP address, ... (generic terms are not supported)
`phonebook(term, target="all", limit=100)` | List the `emails`, `domains` or `urls` related to a domain

```python
from pybots import IntelXAPI

with IntelXAPI("my-api-key") as api:
    for selector in api.phonebook("example.com", target="emails"):
        print(selector['selectorvalue'])
```

### `NuclearLeaksAPI`

This class parses the list of breaches of *Nuclear Leaks* and allows to perform a search on the results. The domain name of the website does not resolve anymore.

## Default credentials

These classes parse websites that list default credentials. They provide the list of `vendors`, `credentials(vendor)` and `search(query)`. `search` returns the matching entries with their `vendor`. For `CIRTnetAPI`, `PasswordsDatabaseAPI` and `RouterPasswordsAPI`, it requests one page per vendor, skipping those that fail, unless a vendor is given with `search(query, vendor=...)`.

**Class** | **Website** | **Notes**
--- | --- | ---
`CIRTnetAPI` | [cirt.net](https://cirt.net/passwords) | Protected by Cloudflare, which may reject the requests (403)
`DataRecoveryAPI` | [datarecovery.com](https://datarecovery.com/rd/default-passwords/) |
`PasswordsDatabaseAPI` | [passwordsdatabase.com](https://www.passwordsdatabase.com) |
`RouterPasswordsAPI` | [routerpasswords.com](https://www.routerpasswords.com) |
`SaynamWebAPI` | sites.google.com | The page now requires to sign in with Google

```python
from pybots import DataRecoveryAPI

with DataRecoveryAPI() as api:
    print(len(api.vendors), "vendors")
    for entry in api.credentials("Cisco")['data']:
        print(entry['username'], entry['password'])
    print(api.search("admin"))
```

## Exposed devices

### `CensysAPI`

This class implements the API v1 of [Censys](https://censys.io), which has been retired. Use `CensysPlatformAPI` instead.

### `CensysPlatformAPI`

This class implements the lookups and the search of the [Censys Platform](https://docs.censys.com/reference/get-started). It requires a personal access token and, for a paid account, the identifier of the organization. The requests consume credits.

**Call** | **Description**
--- | ---
`host(ip)`, `hosts(*ips)` | Get one or multiple hosts, with their services
`certificate(fingerprint)` | Get a certificate from its SHA-256 fingerprint
`webproperty(hostname, port=443)` | Get what is served for a host name
`search(query, page_token=None, page_size=100, fields=None)` | Search for any of these (not available with a free account)

```python
from pybots import CensysPlatformAPI

with CensysPlatformAPI("my-token") as api:
    for service in api.host("1.1.1.1")['services']:
        print(service['port'], service['protocol'])
```

### `InternetDBAPI`

This class implements the API of [InternetDB](https://internetdb.shodan.io), without API key. `host(ip)` returns the `ports`, `hostnames`, `cpes`, `tags` and `vulns` of a host, or an empty dictionary.

### `LeakIXAPI`

This class implements the API of [LeakIX](https://docs.leakix.net/docs/api/), with a free API key. `host(ip)` and `domain(name)` return the `services` and `leaks`. `subdomains(name)` lists the known subdomains.

### `NetlasAPI`

This class implements the lookups of [Netlas](https://docs.netlas.io/automation/api/), with an optional API key. `host(host)` returns a summary about an IP address or a domain. `search(query, start=0)` searches among the scanned services.

```python
from pybots import NetlasAPI

with NetlasAPI("my-api-key") as api:
    for response in api.search("host:example.com"):
        print(response['uri'])
```

### `ShodanAPI`

This class implements the RESTful API documented at [https://developer.shodan.io/api](https://developer.shodan.io/api). Call `info()` first to detect the plan of the API key ; until then, it is considered as a public one and the calls that require a plan are refused.

**Calls** | **Description**
--- | ---
`shodan.host(ip)` | Get the services of a host
`shodan.host.search(query, *facets, page=1)`, `shodan.host.count(query, *facets)` | Search for hosts, or only count them (without using credits)
`shodan.host.search.facets()`, `.filters()`, `.tokens(query)` | Get information about the search queries
`shodan.ports()`, `shodan.protocols()` | List the ports and the protocols that are scanned
`shodan.scan.new(*ips)`, `shodan.scan(id)`, `shodan.scans()`, `shodan.scan.internet(port, protocol)` | Request scans and follow them
`shodan.alert.new(name, filters)`, `shodan.alert(id)`, `shodan.alerts()`, `shodan.alert.edit(id, filters)`, `shodan.alert.delete(id)` | Monitor networks
`shodan.alert.triggers()`, `shodan.alert.trigger(id, trigger)`, `shodan.alert.notifier(id, notifier_id)` | Choose what is notified, and to whom
`notifiers()`, `notifier(id)`, `notifier.new(...)`, `notifier.edit(id, ...)`, `notifier.delete(id)`, `notifier.provider()` | Manage the notification services
`shodan.query()`, `shodan.query.search(query)`, `shodan.query.tags()` | Search among the queries shared by the users
`shodan.datasets()`, `shodan.dataset(name)` | List the datasets and their files
`dns.domain(domain)`, `dns.resolve(*hostnames)`, `dns.reverse(*ips)` | Make DNS lookups
`org()`, `org.member.add(user)`, `org.member.delete(user)` | Manage the organization
`account.profile()`, `info()` | Get information about the account and its plan
`tools.myip()`, `tools.httpheaders()`, `labs.honeyscore(ip)` | Use the other tools

```python
from pybots import ShodanAPI

with ShodanAPI("my-api-key") as api:
    api.info()  # detects the plan
    result = api.shodan.host.count("product:nginx", "country:5")
    print(result['total'], "hosts")
    for country in result['facets']['country']:
        print(country['value'], country['count'])
    print(api.dns.reverse("8.8.8.8", "1.1.1.1"))
```

### `ShodanExploitsAPI`

This class implements the *Exploits* API of Shodan, which now redirects to [CVEDB](https://cvedb.shodan.io) and thus seems to be retired: see [`CVEDBAPI`](#vulnerabilities). Its calls are `exploits.search(query, *facets, page=1)` and `exploits.count(query, *facets)`.

### `ShodanStreamAPI`

This class implements the streaming API documented at [https://developer.shodan.io/api/stream](https://developer.shodan.io/api/stream). Each method (`alerts`, `asn`, `banners`, `countries`, `custom`, `ports` and `vulns`) yields the banners while they are collected.

```python
with ShodanStreamAPI("my-api-key") as api:
    for banner in api.ports(22, 80):
        print(banner['ip_str'])
```

The autonomous systems can be given with or without their prefix, e.g. `api.asn("AS3303", 32475)`.

### `WiGLEAPI`

This class implements the search of Wi-Fi networks of [WiGLE](https://api.wigle.net/swagger). It requires the API name and token of the [account](https://wigle.net/account).

**Call** | **Description**
--- | ---
`network(bssid)` | Get a network from the MAC address of its access point, with the places where it was observed
`search(search_after=None, **filters)` | Search by `ssid`, `ssidlike`, `netid`, `country`, `city`, ... The next page is obtained with the `searchAfter` value of the results

```python
from pybots import WiGLEAPI

with WiGLEAPI("my-api-name", "my-api-token") as api:
    for network in api.search(ssid="MyCompany")['results']:
        print(network['netid'], network['encryption'], network['trilat'], network['trilong'])
```

### `ZoomEyeAPI`

This class implements the API v2 of [ZoomEye](https://www.zoomeye.ai/doc). It requires an API key and the results consume points.

**Call** | **Description**
--- | ---
`account()` | Get information about the account, including the remaining points
`search(query, page=1, page_size=10, fields=None, sub_type="all", facets=None)` | Search for hosts and websites
`vulnerability(id)` | Get a vulnerability, including the query for searching for the related products (`dork`)

```python
from pybots import ZoomEyeAPI

with ZoomEyeAPI("my-api-key") as api:
    results = api.search('title="cisco vpn"', fields=["ip", "port", "country.name"])
    print(results['total'], "results")
    for r in results['data']:
        print(r['ip'], r['port'], r['country.name'])
```

## Reconnaissance

All these classes require an API key.

**Class** | **Service** | **Calls**
--- | --- | ---
`DNSDBAPI` | [DNSDB](https://docs.domaintools.com/api/dnsdb/): current and past DNS records | `rrset(name, rrtype="ANY", limit=1000, days=None)`, `rdata.ip(ip, ...)`, `rdata.name(name, ...)`, `quota()`
`HunterAPI` | [Hunter](https://hunter.io/api-documentation/v2): public professional email addresses | `domain(domain, type=None, limit=10, offset=0)`, `count(domain)`, `find(domain, first_name, last_name)`, `verify(email)`, `account()`
`PublicWWWAPI` | [PublicWWW](https://publicwww.com/docs/api/): source code of websites (paid plans only) | `search(query, page=1, per_page=100, snippets=False)`, `account()`
`SecurityTrailsAPI` | [SecurityTrails](https://docs.securitytrails.com/reference): DNS and WHOIS data, with their history | `domain(name)`, `subdomains(domain)`, `associated(domain)`, `whois(domain)`, `history.dns(name, rrtype="a", page=1)`, `history.whois(domain, page=1)`, `search(page=1, **filters)`, `usage()`

For instance, this lists the domains that used a name server during the last month:

```python
from pybots import DNSDBAPI

with DNSDBAPI("my-api-key") as api:
    for record in api.rdata.name("ns1.example.com", "NS", days=30):
        print(record['rrname'])
```

And this lists the websites that load a given script:

```python
from pybots import PublicWWWAPI

with PublicWWWAPI("my-token") as api:
    for site in api.search(['"angular.min.js"', "site:be"])['results']:
        print(site['rank'], site['url'])
```

## Malware

### `VirusTotalAPI`

This class implements the [API v2](https://docs.virustotal.com/v2.0/reference) of VirusTotal. The calls that require a private API key are refused, unless `public=False` is given.

**Call** | **Description**
--- | ---
`file.scan(filename)`, `file.rescan(hash)`, `file.report(hash)` | Scan a file and get its report
`url.scan(url)`, `url.report(url, scan=False)` | Scan a URL and get its report
`domain.report(domain)`, `ip.report(ip)` | Get what is known about a domain or an IP address
`comments.get(resource)`, `comments.put(resource, comment)` | Read or post comments
`file.behaviour(hash)`, `file.download(hash)`, `file.traffic(hash)`, `url.feed(package)` | Get more data (private API key required)

```python
import hashlib
from pybots import VirusTotalAPI

with open("sample.bin", 'rb') as f:
    sha256 = hashlib.sha256(f.read()).hexdigest()
with VirusTotalAPI("my-api-key") as api:
    report = api.file.report(sha256)
    if report['response_code'] == 1:
        print(report['positives'], "detections out of", report['total'])
    else:
        api.file.scan("sample.bin")  # not known yet
```

!!! warning "Confidentiality"
    The files sent with `file.scan` are shared with the partners of VirusTotal. Look for the hash first, as above, and do not send confidential files.

## Threat intelligence

**Class** | **Calls** | **Credentials**
--- | --- | ---
`CertSpotterAPI` | `issuances(domain, after=None, subdomains=True, max_pages=10)` | Optional API key
`GreyNoiseAPI` | `community(ip)` | Optional API key
`PulsediveAPI` | `indicator(value)`, `threat(name)`, `search(query, type="indicators", limit=None)` | Optional API key
`RansomwareLiveAPI` | `recent()`, `search(keyword)`, `country(code)`, `groups()` | None (personal use only)
`ThreatFoxAPI` | `iocs(days=3)`, `search(term, exact=False)`, `hash(value)` | Free Auth-Key
`URLhausAPI` | `lookup.host(host)`, `lookup.url(url)`, `lookup.payload(hash)`, `recent(limit=100)` | Free Auth-Key

`issuances` accepts the identifier of the last known certificate, for only getting the new ones:

```python
from pybots import CertSpotterAPI

with CertSpotterAPI() as api:
    known = api.issuances("example.com")
    new = api.issuances("example.com", after=known[-1]['id'] if known else None)
    print(len(known), "certificates,", len(new), "new")
```

## Vulnerabilities

None of these classes requires an API key.

**Class** | **Service** | **Calls**
--- | --- | ---
`CVEDBAPI` | [CVEDB](https://cvedb.shodan.io), by Shodan: scores and known exploitation in a single request | `cve(id)`, `product(name, kev=False, limit=20)`
`EPSSAPI` | [EPSS](https://www.first.org/epss/): probability of exploitation within the next 30 days | `scores(*cves)`
`KEVAPI` | [Known exploited vulnerabilities](https://www.cisa.gov/known-exploited-vulnerabilities-catalog), by the CISA | `catalog()`, `entries(*cves)`, `search(query)`
`NVDAPI` | [National Vulnerability Database](https://nvd.nist.gov): full details (a free API key raises the limit) | `cve(id)`, `search(keywords, limit=20, start=0)`
`OSVAPI` | [OSV](https://osv.dev): vulnerabilities of open source packages | `package(name, version=None, ecosystem="PyPI")`, `vulnerability(id)`

```python
from pybots import EPSSAPI, KEVAPI

with KEVAPI() as kev, EPSSAPI() as epss:
    entries = kev.search("log4j")
    scores = epss.scores(*[e['cveID'] for e in entries])
    for e in entries:
        print(e['cveID'], e['dateAdded'], scores.get(e['cveID'], {}).get('epss'))
```

!!! note

    CVEDB sometimes does not answer, especially for a vulnerability that does not exist. An `APIError` is then raised after 30 seconds.
