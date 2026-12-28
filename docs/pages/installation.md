# Installation

PyBots requires Python 3.10 or later. It is available on [PyPi](https://pypi.python.org/pypi/pybots/):

```sh
pip install pybots
```

## Optional dependencies

**Package** | **Purpose**
--- | ---
`dnstwist`, `dnspython` | Finding lookalike domains with [`LookalikeBot`](bots.md#lookalikebot) ; install them with `pip install pybots[lookalike]`
`jmespath`, `jsonpath`, `yaql` | Search backends for the API's inheriting from [`SearchAPI`](core.md#searchapi)
`selenium` | Getting a Cloudflare security clearance (`pybots.core.utils.get_clearance`)

[`GitRecoveryBot`](bots.md#gitrecoverybot) also needs the `git` command.
