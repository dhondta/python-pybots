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

This class implements the API v1 of [Censys](https://censys.io), which has been retired (`search`, `view` and `report`, each for `ipv4`, `websites` or `certificates`, as well as `account` and `data`). It needs to be ported to the Censys Platform API.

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

This class implements the *Exploits* API of Shodan, which now redirects to [CVEDB](https://cvedb.shodan.io) and thus seems to be retired. Its calls are `exploits.search(query, *facets, page=1)` and `exploits.count(query, *facets)`.

### `ShodanStreamAPI`

This class implements the streaming API documented at [https://developer.shodan.io/api/stream](https://developer.shodan.io/api/stream). Each method (`alerts`, `asn`, `banners`, `countries`, `custom`, `ports` and `vulns`) yields the banners while they are collected.

```python
with ShodanStreamAPI("my-api-key") as api:
    for banner in api.ports(22, 80):
        print(banner['ip_str'])
```

The autonomous systems can be given with or without their prefix, e.g. `api.asn("AS3303", 32475)`.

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
