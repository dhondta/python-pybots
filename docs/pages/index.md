# PyBots

[![Build Status](https://github.com/dhondta/python-pybots/actions/workflows/python-package.yml/badge.svg)](https://github.com/dhondta/python-pybots/actions/workflows/python-package.yml)
[![Security](https://github.com/dhondta/python-pybots/actions/workflows/security.yml/badge.svg)](https://github.com/dhondta/python-pybots/actions/workflows/security.yml)

**Create your robot clients with Python.** Scrape a website, solve a CTF challenge, query an API, drive a program or send an email: PyBots gives you a ready-made client for each of them, always used the same way. You write the logic, the bot handles the connection.

```sh
pip install pybots
```

![A short bot answering the questions of a TCP server](img/demo.svg)

## See it in action

=== "Web page"

    ```python
    from pybots import HTTPBot

    with HTTPBot("https://books.toscrape.com") as bot:
        bot.get("/catalogue/category/books/travel_2/index.html")
        for book in bot.soup.select(".product_pod")[:3]:
            print(book.select_one(".price_color").text, book.h3.a['title'])
    ```

    ```text
    £45.17 It's Only the Himalayas
    £49.43 Full Moon over Noah’s Ark: An Odyssey to Mount Ararat and Beyond
    £48.87 See America: A Celebration of Our National Parks & Treasured Sites
    ```

=== "JSON API"

    ```python
    from pybots import JSONBot

    with JSONBot("https://pypi.org") as bot:
        for package in ["requests", "beautifulsoup4"]:
            info = bot.get("/pypi/{}/json".format(package)).json['info']
            print(info['name'], info['version'], "-", info['summary'])
    ```

    ```text
    requests 2.34.2 - Python HTTP for Humans.
    beautifulsoup4 4.15.0 - Screen-scraping library
    ```

=== "Login form"

    ```python
    from pybots import HTTPBot

    with HTTPBot("https://quotes.toscrape.com") as bot:
        bot.get("/login")
        token = bot.soup.find("input", {'name': "csrf_token"})['value']
        bot.post("/login", data={'csrf_token': token, 'username': "me", 'password': "secret"})
        print("Logged in:", bot.soup.find("a", href="/logout") is not None)
    ```

    ```text
    Logged in: True
    ```

=== "Crawler"

    ```python
    from pybots import CrawlerMixin, HTTPBot

    class Crawler(CrawlerMixin, HTTPBot):
        pass

    with Crawler("https://quotes.toscrape.com") as bot:
        for url in bot.crawl(max_pages=5):
            print(url)
    ```

    ```text
    https://quotes.toscrape.com
    https://quotes.toscrape.com/
    https://quotes.toscrape.com/login
    https://quotes.toscrape.com/author/Albert-Einstein
    https://quotes.toscrape.com/tag/change/page/1/
    ```

=== "Leaked passwords"

    ```python
    from pybots import PwnedPasswordsBot

    with PwnedPasswordsBot() as bot:
        counts = bot.counts("123456", "correct horse battery staple", "xK9#vQ2!pLm7@wRz")
        for password, count in counts.items():
            print("{:<30} seen {} times".format(password, count))
    ```

    ```text
    123456                         seen 210463629 times
    correct horse battery staple   seen 391 times
    xK9#vQ2!pLm7@wRz               seen 0 times
    ```

=== "Data breaches"

    ```python
    from pybots import HaveIBeenPwnedBot

    with HaveIBeenPwnedBot() as bot:
        for domain, breaches in bot.breaches_from_list("adobe.com", "linkedin.com").items():
            for b in breaches:
                print(b['BreachDate'], b['Name'], "-", "{:,}".format(b['PwnCount']), "accounts")
    ```

    ```text
    2013-10-04 Adobe - 152,445,165 accounts
    2012-05-05 LinkedIn - 164,611,595 accounts
    2023-11-04 LinkedInScrape2023 - 19,788,753 accounts
    2021-04-08 LinkedInScrape - 125,698,496 accounts
    ```

=== "Program"

    ```python
    from pybots import ProcessBot

    with ProcessBot("bc -l", timeout=5) as bot:
        print(bot.send_receive("scale=20; 4*a(1)").strip())
    ```

    ```text
    3.14159265358979323844
    ```

=== "Email"

    ```python
    from pybots import SMTPBot

    credentials = ("me@example.com", "password")
    with SMTPBot("smtp.example.com", security="starttls", auth=credentials) as bot:
        to = ["you@example.com", "boss@example.com"]
        bot.sendmail(to, "Report", "See the attachment.", "report.pdf")
    ```

All these examples can be run as is, except the last one, which needs your own mail server. *Program* requires the `bc` command.

## Where to go next

<div class="grid cards" markdown>

-   **[Get started](generalities.md)**

    Logging, proxy, hooks and error handling: what all the bots have in common.

-   **[Pick a protocol](core.md)**

    HTTP, JSON, TCP, UDP, IRC, Telnet, FTP, SMTP and local programs.

-   **[Query security services](apis.md)**

    Shodan, Censys, Have I Been Pwned?, VirusTotal, vulnerabilities, certificates, ransomware, lookalike domains and more.

-   **[Copy a recipe](examples/recipes.md)**

    Complete scripts: monitoring, reports, backups, webhooks, ...

-   **[Solve challenges](bots.md#ctf-bots)**

    Bots for RingZer0 and Root-Me that get the inputs and submit your answer.

-   **[Create your own bot](create.md)**

    Subclass a bot and only write what is specific to your target.

</div>

-----

## Rationale

This library is born from the need of making computations while communicating the results to a remote host with time constraints. Furthermore, rewriting the same lines of code repeatedly for handling the session with the remote host while the computation could hold in only a few lines made scripting this kind of application a huge mess.

Hence, it was interesting to regroup some base features and machinery inside a few classes handling common protocols in a clean and modular way in order to hide the session-side and only let the computation-side for future scripts. This way, some classes could be particularized for handling more specific communications with security-related Web services (e.g. [Shodan](https://shodan.io), [Censys](https://censys.io)) or CTF websites (e.g. [RingZer0](https://ringzer0ctf.com), [Root-Me](https://www.root-me.org)).

-----

## Definitions

In the remainder of this documentation, the following terms are used:

- **Template**: The base class that holds non-network-related machinery (e.g. logging).

- **General-purpose bots**: The general classes, inheriting from the template, that handles network-related machinery regarding available/built-in Python packages.

- **Specific-purpose bots**: The specific classes, inheriting from general classes, that handles more particular protocols.

- **API classes**: The classes implementing full API's of Web services, relying on bots.

- **Application-related bots**: The particular classes, inheriting from specific classes, that abstract application-level communications with the target hosts.
