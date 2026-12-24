# pymyenergi

An async Python library and command line tool for [myenergi](https://myenergi.com) devices: Zappi, Eddi, Harvi and Libbi. It is the library behind the Home Assistant integration [ha-myenergi](https://github.com/CJNE/ha-myenergi).

> [!IMPORTANT]
> This project is not supported by myenergi. It uses undocumented cloud APIs that can change or stop working without warning.

## What it can do

| Device | Read | Control |
| --- | --- | --- |
| Hub (site) | Grid, generation, charging and battery power, home consumption, voltage, frequency, energy totals, energy provider\*, tariff\* | Tariff\* |
| Zappi | Status, plug status, faults, running boost, charge mode, power per CT, locks, boost settings, energy history | Charge mode, boost, smart boost, stop, unlock, minimum green level, phases, priority, export margin\* |
| Eddi | Status, active heater, temperatures, power per CT, energy history | Mode, boost, heater priority, device priority |
| Harvi | Power per CT | |
| Libbi | Status, state of charge, mode, power per CT, energy history, charge target\*, charge from grid\* | Mode, priority, charge target\*, charge from grid\*, export margin\* |

\* Needs the app login, see [Credentials](#credentials).

## Documentation

- [Command line](https://github.com/CJNE/pymyenergi/blob/main/docs/cli.md): every `myenergi` command, with examples
- [Library](https://github.com/CJNE/pymyenergi/blob/main/docs/library.md): classes, methods, properties and errors
- [Home Assistant](https://github.com/CJNE/pymyenergi/blob/main/docs/home-assistant.md): how ha-myenergi uses the library
- [Backend APIs](https://github.com/CJNE/pymyenergi/blob/main/docs/api.md): the myenergi servers, logins and endpoints
- [Reply fields and codes](https://github.com/CJNE/pymyenergi/blob/main/docs/api-fields.md): what the fields and status codes in the replies mean

## Installation

Python 3.12 or newer is required.

```bash
python -m venv .venv
source .venv/bin/activate
pip install pymyenergi
```

Update with `pip install --upgrade pymyenergi`. This also installs the `myenergi` command.

## Credentials

There are two separate logins:

| Login | What you need | Used for |
| --- | --- | --- |
| Hub login (required) | Hub serial number and API key | Reading all devices and most controls |
| App login (optional) | Email and password of the myenergi app | Zappi and Libbi export margin, Libbi charge target, Libbi charge from grid, tariff |

Create the API key in your [myenergi account](https://myaccount.myenergi.com); see [How do I get an API key?](https://support.myenergi.com/hc/en-gb/articles/5069627351185-How-do-I-get-an-API-key-). The API key is not your app password.

The library sends the credentials only to myenergi servers and, for the app login, to the AWS Cognito service myenergi uses. It does not save them to disk.

## Quick start

Command line:

```bash
myenergi overview
myenergi zappi show
myenergi zappi mode eco+
```

Library:

```python
import asyncio

from pymyenergi.client import MyenergiClient
from pymyenergi.connection import Connection


async def main() -> None:
    conn = Connection("12345678", "your-api-key")
    client = MyenergiClient(conn)
    for zappi in await client.get_devices("zappi"):
        print(f"{zappi.name}: {zappi.status}, charge mode {zappi.charge_mode}")
    await conn.asyncClient.aclose()


asyncio.run(main())
```

More complete scripts: [example.py](https://github.com/CJNE/pymyenergi/blob/main/example.py) and [example_zappi.py](https://github.com/CJNE/pymyenergi/blob/main/example_zappi.py).

## Help and contributing

- Problem in Home Assistant: open an issue in [ha-myenergi](https://github.com/CJNE/ha-myenergi/issues).
- Problem with the library or command line: open an issue in [pymyenergi](https://github.com/CJNE/pymyenergi/issues).
- Security problem: follow the [security policy](https://github.com/CJNE/pymyenergi/blob/main/SECURITY.md).

To run the tests:

```bash
pip install -r requirements_test.txt
pytest tests
ruff check . && ruff format --check .
```

## Credits

[twonk](https://github.com/twonk/MyEnergi-App-Api) for documenting the unofficial API.

## License

[MIT](https://github.com/CJNE/pymyenergi/blob/main/LICENSE)
