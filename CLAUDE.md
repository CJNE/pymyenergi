# CLAUDE.md

Guidance for AI assistants (and humans) working on this repository.

## What this is

`pymyenergi` is the Python library and CLI behind the Home Assistant
integration [ha-myenergi](https://github.com/CJNE/ha-myenergi). It talks to the
myenergi cloud for Zappi, Eddi, Harvi and Libbi. The library is published on
PyPI and ha-myenergi pins an exact version, so many people depend on it.

The maintainer relies on AI to write and test changes and does not review code
line by line. The rules below are the safety net. Follow them every time.

## Priorities, in order

1. **Don't break callers.** ha-myenergi and other users call the public classes
   and methods. Don't rename or remove them or change what they return. Add a
   new name and keep the old one, or deprecate it with a warning.
2. **Simple, readable code.** The obvious solution. No clever abstractions, no
   speculative features, no unrelated refactors.
3. **Tests prove every change.** A change without a test is not done.

## Layout

```
pymyenergi/
  connection.py   HTTP, digest login (hub serial + API key) and app login (Cognito)
  client.py       MyenergiClient: fetches all devices, site totals
  base_device.py  BaseDevice (all devices), MeteredDevice (Zappi, Eddi, Libbi), history
  zappi.py, eddi.py, harvi.py, libbi.py   one file per device
  values.py       turns a sent value into the declared type
  hub.py, tariff.py        account, energy provider and prices (app login)
  app_read.py, export_margin.py   when to read from the app server, the export margin
  exceptions.py   MyenergiException, WrongCredentials, TimeoutException
  cli.py          the `myenergi` command
docs/             library.md, api.md, api-fields.md: what the API sends and means
tests/            pytest; test_<module>.py per module; fixtures/ holds API replies
```

## Commands

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
pytest tests                       # whole suite
pytest tests/test_zappi.py -k phase
ruff check . && ruff format --check .
mypy
codespell --ignore-words-list=ect --skip=tests/fixtures
```

Before every push: tests and `mypy` pass, `ruff check` and `ruff format --check` are
clean. CI runs the same on Python 3.12, 3.13 and 3.14, plus codespell and zizmor.

## Test-driven development (required)

1. Write a test that shows the bug or missing behaviour. Run it and confirm it
   fails for the right reason.
2. Make the smallest change that makes it pass.
3. Run the whole suite and the linters.

Guidelines:

- Never call the real myenergi API. Fake `Connection` (or use `pytest-httpx`)
  and feed recorded replies from `tests/fixtures/`.
- Strip serials, emails and keys from recorded replies.
- One test per behaviour, with a docstring saying what it proves.
- Never skip, delete or loosen a test to get CI green.

## Code design

- **Decode and pass on.** The library gives what myenergi sends, with a name, a type
  and a unit. Corrections and combinations with other data belong in ha-myenergi.
- **One rule, one place.** What two devices share goes in `BaseDevice` or
  `MeteredDevice`. Search there before you add something to a device file.
- **The same for every device.** The same field has the same property name, type and
  meaning on the Zappi, Eddi, Libbi and Harvi. A difference needs a reason in the
  API, in a short comment.
- **The obvious solution.** Plain `if` over clever one-liners, early returns, small
  functions. No options, retries or fallbacks that nobody asked for.
- **Strict types.** Read a field with `_int`, `_float`, `_str` or `_bool`, and convert
  input (CLI too) as early as possible. No `Any` where the type is known.
- **Comments say why, never what.** Every module, class and function has a one-line
  docstring.
- **Evidence.** A new meaning of a field or code comes from a recording, the app or
  myenergi's documents. Mark a guess with `?` in `docs/api-fields.md`.

## Library rules

- **Credentials**: the hub serial, API key and app login go only to
  `*.myenergi.net` and `myaccount.myenergi.com`. Never log them or put them in
  exception messages.
- **Async**: everything that does I/O is `async`. No blocking calls in the event
  loop (the `pycognito` login is blocking today; don't add more).
- **Timeouts**: every request has a timeout.
- **Errors**: raise `MyenergiException` or a subclass. A wrong reply body (HTTP
  200 with an error object) is an error, not data. Use `raise ... from err`.
- **Unknown data**: the API is undocumented. A missing or strange field must not crash
  a refresh. It gives `None`, never 0 or a normal state. A code without a name gives
  `None` too, and one warning with the raw value. Only in history rows does a missing
  key mean 0.
- **Extra requests are optional**: a failing app server or history read must not stop
  the device values.
- **Docs**: a changed property, field or code also changes `docs/`.
- **Home Assistant**: ha-myenergi must stay compatible. When a change affects
  it, say so in the PR. Bumping the version needs a matching pin in
  ha-myenergi (`manifest.json`, `requirements_test.txt` and `tests.yaml`).

## Pull requests

- One concern per PR, small diffs. Never combine a fix, CI or workflow changes,
  dependency bumps and AI-guidance changes.
- Branch from the latest `main`, push the branch to CJNE/pymyenergi, open the PR
  as a draft, mark it ready once CI is green. When PRs depend on each other, say
  so in the body and merge them in order with a merge commit, not squash.
  A PR merged into another branch has not reached `main`.
- Title: imperative, plain English. Body: what users saw, the cause, the fix, how
  it's tested. Fill in `.github/pull_request_template.md`.
- Flag anything callers will notice at the top of the PR.
- Never push to `main`, force-push someone else's branch, or post, close or merge
  on GitHub without the maintainer's approval. Draft the text and ask.
- Read your own diff before pushing; remove unrequested changes and code you
  can't explain (Home Assistant [AI policy](https://contributors.home-assistant.io/start/ai-policy/)).

## Working with the maintainer

- Explain choices in plain language; the maintainer decides direction.
- With more than one reasonable fix, present options and a recommendation first.
