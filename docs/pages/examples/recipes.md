# Recipes

These scripts combine several bots to automate a complete task. Adapt the host names and the credentials, then run them as is, e.g. from a scheduled job.

## Get an email when a website is down

```python
from pybots import HTTPBot, SMTPBot

SITES = ["https://www.example.com", "https://shop.example.com"]

down = []
for url in SITES:
    with HTTPBot(url) as bot:
        bot.get(timeout=10)
        if bot.response is None:
            down.append("{}: no response".format(url))
        elif bot.response.status_code != 200:
            down.append("{}: status {}".format(url, bot.response.status_code))

if down:
    with SMTPBot("smtp.example.com", security="starttls", auth=("me@example.com", "password")) as smtp:
        smtp.sendmail("admin@example.com", "{} website(s) down".format(len(down)), "\n".join(down))
```

## Save the content of a website to a CSV file

This one follows the *Next* links of [quotes.toscrape.com](https://quotes.toscrape.com), a website made for practicing. It works without any change:

```python
import csv
from pybots import HTTPBot

with HTTPBot("https://quotes.toscrape.com") as bot, open("quotes.csv", 'w', newline="") as f:
    writer, page = csv.writer(f), "/"
    writer.writerow(["author", "quote"])
    while page:
        bot.get(page)
        for quote in bot.soup.select(".quote"):
            writer.writerow([quote.select_one(".author").text, quote.select_one(".text").text])
        link = bot.soup.select_one("li.next a")
        page = link['href'] if link else None
```

## Send a report of the data breaches of your domains

```python
from pybots import HaveIBeenPwnedBot, SMTPBot

with HaveIBeenPwnedBot() as bot:
    found = bot.breaches_from_list("example.com", "example.org")

rows = ["<tr><td>{}</td><td>{BreachDate}</td><td>{Title}</td><td>{PwnCount:,}</td></tr>".format(domain, **breach)
        for domain, breaches in found.items() for breach in breaches]
if rows:
    html = "<table><tr><th>Domain</th><th>Date</th><th>Breach</th><th>Accounts</th></tr>{}</table>"
    with SMTPBot("smtp.example.com", security="ssl", auth=("me@example.com", "password")) as smtp:
        smtp.sendmail("security@example.com", "Data breaches", html.format("".join(rows)), html=True)
```

## Back up the configuration of network devices

The configuration is read through Telnet, then stored on an FTP server using TLS:

```python
import re
import time
from pybots import FTPBot, TelnetBot

DEVICES = ["switch1.example.com", "switch2.example.com"]
PROMPT = re.compile(r"^\S+# ?$", re.M)

with FTPBot("ftp.example.com", username="backup", password="password", tls=True) as ftp:
    for host in DEVICES:
        with TelnetBot(host, timeout=10) as device:
            if not device.login("admin", "password", prompt=r"\S+# ?$"):
                print("Cannot log in to", host)
                continue
            device.write("show running-config")
            config = device.read_until(PROMPT, limit=1000)
        filename = "{}-{}.txt".format(host, time.strftime("%Y%m%d"))
        with open(filename, 'w') as f:
            f.write(config)
        ftp.upload(filename, "/backups/" + filename)
```

!!! warning "Telnet"
    Telnet sends everything in clear, including the password. Only use it on a trusted network.

## Announce the new version of a package on IRC

```python
import os
from pybots import IRCBot, JSONBot

PACKAGE, STATE = "requests", "last-version.txt"

with JSONBot("https://pypi.org") as bot:
    version = bot.get("/pypi/{}/json".format(PACKAGE)).json['info']['version']

last = open(STATE).read() if os.path.exists(STATE) else None
if version != last:
    with IRCBot("irc.example.com", channel="#python", nickname="releasebot") as irc:
        irc.msg("#python", "{} {} is available".format(PACKAGE, version))
    with open(STATE, 'w') as f:
        f.write(version)
```

## Test that an application calls a webhook

A temporary URL is created on [PostBin](https://www.postb.in), then the request received is checked. Here, the application is simulated by a `JSONBot`:

```python
from pybots import JSONBot, PostBinBot

with PostBinBot(clean=True) as postbin:
    webhook = postbin.create()
    with JSONBot(webhook.url) as app:  # replace this with your application
        app.post(json={'event': "order.created", 'id': 42})
    request = webhook.pop()
    assert request is not None, "The webhook was not called"
    assert request.body['event'] == "order.created"
    print("Webhook called with", request.body)
```

## Solve a proof of work before talking to a service

Many CTF services first ask for a value whose hash starts with some zeros:

```python
import re
from hashlib import sha256
from itertools import count
from pybots import TCPBot

PREFIX = re.compile(r"sha256\((\w+) \+ \?\) starts with 0000")

class ChallengeBot(TCPBot):
    def preamble(self):
        prefix = PREFIX.search(self.read_until(PREFIX)).group(1)
        self.write(next(str(i) for i in count() if sha256((prefix + str(i)).encode()).hexdigest().startswith("0000")))

with ChallengeBot("challenge.example.com", 1337) as bot:
    # the proof of work is already done here
    print(bot.read_until("\n> "))
```
