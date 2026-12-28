# Contributing

Contributions are welcome, especially new bots and API classes (see [Creating bots](create.md)).

## Reporting issues

Open an issue on [GitHub](https://github.com/dhondta/python-pybots/issues) and include:

- the PyBots version and the Python version;
- the exact code and its output with `verbose=True` (without your API keys, passwords or session cookies).

## Security

Please do **not** report vulnerabilities in public issues. See the [security policy](https://github.com/dhondta/python-pybots/blob/main/SECURITY.md): report them privately through the repository's *Security* tab (*Report a vulnerability*).

Dependencies are monitored by Dependabot and audited with [pip-audit](https://github.com/pypa/pip-audit) by the `security` workflow (`.github/workflows/security.yml`), on every push and pull request to `main` and weekly.

## Development setup

```console
$ git clone https://github.com/dhondta/python-pybots
$ cd python-pybots
$ pip install -e .
$ pip install pytest pytest-cov jmespath jsonpath yaql
$ pytest --cov=pybots
```

The tests only use local servers ; they do not request anything from the Internet. Those of the optional search backends (`jmespath`, `jsonpath` and `yaql`) are skipped if the packages are missing.

The tests are in `tests/`, whose `utils.py` provides local HTTP and TCP servers. They cover all the lines of the package ; please keep it so when adding code. `pytest --cov=pybots --cov-branch --cov-report=term-missing` shows what is not covered yet.

pytest and coverage are configured in `pyproject.toml`. CI (`.github/workflows/python-package.yml`) runs the tests on Python 3.10 to 3.13 and publishes the coverage badge to the `coverage-badge` branch.

## Releasing

The version is stored in `src/pybots/VERSION.txt`. On every push to `main`, CI checks whether that version is already on PyPI. If not, it builds the package and publishes it.

## Building this documentation

```console
$ pip install -r docs/requirements.txt
$ mkdocs serve -f docs/mkdocs.yml          # live preview at http://127.0.0.1:8000
$ mkdocs build --strict -f docs/mkdocs.yml # what Read the Docs runs
```

Read the Docs builds the site from `.readthedocs.yaml` at the root of the repository.
