# Available bots

## Security Web service bots

These bots add bulk operations to the related [API classes](apis.md).

### `CensysBot`

This bot relies on the `CensysAPI` and aims to perform some common requests about hosts listed on Censys. It does not work anymore, until the API class is ported to the new API of Censys.

```python
with CensysBot(api_id, api_secret) as bot:
    result = bot.hosts_from_ips_file(ips_path)
```

### `HaveIBeenPwnedBot`

This bot gets the breaches per domain, from a list of email addresses or domains.

```python
with HaveIBeenPwnedBot() as bot:
    breaches = bot.breaches_from_list("user@example.com", "example.org")
    breaches = bot.breaches_from_file("emails.txt")
```

### `PwnedPasswordsBot`

This bot returns the passwords that appear in known breaches.

```python
with PwnedPasswordsBot() as bot:
    pwned = bot.check_from_list("password", "a much better password")
```

### `ShodanBot`

This bot summarizes the services of a list of IP addresses or networks.

```python
with ShodanBot(api_key) as bot:
    hosts = bot.hosts_from_list("1.1.1.1", "192.0.2.0/24")
```

Only the first page of results is requested for each IP address or network. A warning is logged if there are more.

### Unavailable services

`GhostProjectBot`, `HaveIBeenSoldBot` and `NuclearLeaksBot` are kept but the related services are not available anymore (see [the API's](apis.md#data-breaches)).

## Utility bots

### `GitRecoveryBot`

This bot recovers a repository from a website that exposes its `.git` folder. It works in the current directory, which must not already be a Git repository.

```python
with GitRecoveryBot("http://www.example.com/") as bot:
    bot.checkout("main")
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
```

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
```

### `ZSISBot`

This bot gets the challenge in `bot.inputs['challenge']` and submits the `answer` attribute while exiting the context. The domain name of the website does not resolve anymore.
