# Available bots

## Security Web service bots

These bots add bulk operations to the related [API classes](apis.md).

### `CensysBot`

This bot relies on the `CensysAPI` and aims to perform some common requests about hosts listed on Censys. It does not work anymore, until the API class is ported to the new API of Censys.

```python
with CensysBot(api_id, api_secret) as bot:
    result = bot.hosts_from_ips_file(ips_path)
```

**Method** | **Description**
--- | ---
`hosts_from_ip(*ips)`, `hosts_from_ips_file(path)` | Get the open ports and the country of IP addresses or networks
`hosts_from_certificate(*domains, expired=True)`, `hosts_from_domains_file(path)` | List the host names of domains, from the Certificate Transparency logs

```python
from pybots import CensysBot

with CensysBot("my-api-id", "my-api-secret") as bot:
    for name, certificates in bot.hosts_from_certificate("example.com", expired=False).items():
        print(name, [c['Fingerprint'] for c in certificates])
```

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
