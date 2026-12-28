# Available API's

Each class is instantiated with its credentials, if any, then used as a context manager. For instance:

```python
from pybots import ShodanAPI

with ShodanAPI("my-api-key") as api:
    print(api.shodan.host("1.1.1.1"))
```

An `APIError` (from `pybots.core.utils.api`) is raised when a service returns an error, does not respond or, for the websites that are parsed, when the layout of the page has changed. A `ValueError` is raised when an argument is not valid ; in this case, nothing is sent.

## Data breaches

### `DeHashedAPI`

This class implements the API v2 of [DeHashed](https://dehashed.com) (`search`, `search.account`, `search.domain`). Only an API key is required ; the email address of the account is not used anymore.

### `GhostProjectAPI`

This class is disabled, as [GhostProject](https://ghostproject.fr) has become paid.

### `HaveIBeenPwnedAPI`

This class implements the API of *Have I Been Pwned?* documented at [https://haveibeenpwned.com/API/v3](https://haveibeenpwned.com/API/v3). An API key is only required for searching by account.

### `PwnedPasswordsAPI`

This class implements the API of *Pwned Passwords* (part of *Have I Been Pwned?*). Only the first characters of the hash of the password are sent.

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

## Exposed devices

### `CensysAPI`

This class implements the API v1 of [Censys](https://censys.io), which has been retired. It needs to be ported to the Censys Platform API.

### `ShodanAPI`

This class implements the RESTful API documented at [https://developer.shodan.io/api](https://developer.shodan.io/api). Call `info()` first to detect the plan of the API key ; until then, it is considered as a public one and the calls that require a plan are refused.

### `ShodanExploitsAPI`

This class implements the *Exploits* API of Shodan, which now redirects to [CVEDB](https://cvedb.shodan.io) and thus seems to be retired.

### `ShodanStreamAPI`

This class implements the streaming API documented at [https://developer.shodan.io/api/stream](https://developer.shodan.io/api/stream). Each method yields the banners while they are collected.

```python
with ShodanStreamAPI("my-api-key") as api:
    for banner in api.ports(22, 80):
        print(banner['ip_str'])
```

The autonomous systems can be given with or without their prefix, e.g. `api.asn("AS3303", 32475)`.

## Malware

### `VirusTotalAPI`

This class implements the [API v2](https://docs.virustotal.com/v2.0/reference) of VirusTotal, i.e. `file.report`, `file.scan`, `url.report`, `domain.report` or `ip.report`. The calls that require a private API key are refused, unless `public=False` is given.
