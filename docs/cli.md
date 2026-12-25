# Command line

`pip install pymyenergi` installs the `myenergi` command.

```
myenergi [options] <command> [-s SERIAL] [action] [arguments]
```

Global options go **before** the command: `myenergi --json zappi show`, not `myenergi zappi show --json`.

## Logging in

The command looks for each credential in this order:

1. The options `-u`, `-p`, `-e` and `-a`.
2. The configuration files `./.myenergi.cfg` and `~/.myenergi.cfg`. If both exist, values in your home folder win.
3. A prompt. Press Enter at the app email prompt to continue without the app login.

A configuration file is the safest choice, because passwords typed as options end up in your shell history. Protect it with `chmod 600 ~/.myenergi.cfg`.

```ini
[hub]
serial=12345678
password=your-api-key
app_email=you@example.com
app_password=your-app-password
```

`app_email` and `app_password` are optional. Actions marked "app login" below need them.

## Global options

| Option | Meaning |
| --- | --- |
| `-u`, `--username` | Hub serial number |
| `-p`, `--password` | API key |
| `-e`, `--app_email` | Email of the myenergi app |
| `-a`, `--app_password` | Password of the myenergi app |
| `--skip-oauth` | Do not use or ask for the app login |
| `-j`, `--json` | Print the raw API data as JSON. Works with `list`, `show` and `energy` |
| `-d`, `--debug` | Print debug logging. It contains serial numbers, so check it before sharing |
| `--version` | Print the version. No login needed |
| `-h`, `--help` | Print help. Also works after a command: `myenergi zappi --help` |

## Choosing a device

Without `-s`, an action applies to **every** device of that kind. With two Zappis, `myenergi zappi mode stopped` stops both. Use `-s` to pick one:

```bash
myenergi list
myenergi zappi -s 16042300 mode stopped
```

## All devices

| Command | What it does |
| --- | --- |
| `list` | List all devices |
| `list -k zappi` | List one kind: `zappi`, `eddi`, `harvi` or `libbi` |
| `overview` | Site power, energy today and all devices |

## `myenergi tariff`

The tariff belongs to the hub, so it works without a Libbi. It needs the app login.

| Action | Arguments | What it does |
| --- | --- | --- |
| `show` | | Print the energy provider and tariff. With `--json`, print the tariff in the format `set` takes |
| `set` | JSON | Replace the whole tariff |

```bash
myenergi tariff show
myenergi --json tariff show > tariff.json
myenergi tariff set "$(cat tariff.json)"
```

### Tariff format

Used by `myenergi tariff set`.

A tariff is a list of blocks. Every day of the week must appear in exactly one block.

| Key | Meaning |
| --- | --- |
| `days` | Days the block applies to. 0 is Sunday, 1 is Monday, 6 is Saturday |
| `default_price` | Optional price for all times without a band. Without it, the bands must cover the whole day |
| `bands` | Periods with their own price |
| `from`, `to` | Start and end of a band in minutes after midnight, 0 to 1440, in steps of 30 |
| `price` | Price of the band |

This example is cheap from 02:00 to 05:00 on weekdays, and from 00:00 to 07:00 at the weekend:

```json
[
  {
    "days": [1, 2, 3, 4, 5],
    "default_price": 15,
    "bands": [{ "from": 120, "to": 300, "price": 1 }]
  },
  {
    "days": [0, 6],
    "default_price": 15,
    "bands": [{ "from": 0, "to": 420, "price": 1 }]
  }
]
```

`set` can only change a tariff that already exists. Set one up in the myenergi app first.

## `myenergi zappi`

| Action | Arguments | What it does |
| --- | --- | --- |
| `show` | | Print all settings and readings |
| `energy` | | Print the energy used today in kWh |
| `mode` | `fast`, `eco`, `eco+` or `stopped` | Set the charge mode |
| `stop` | | Stop charging |
| `boost` | kWh | Start a boost. The Zappi must be in Eco or Eco+ |
| `smart-boost` | kWh, time | Boost, ready by a time such as `07:00` |
| `mingreen` | 0 to 100 | Set the minimum green level in % |
| `priority` | number | Set the device priority |
| `cancel-delay` | | Cancel the smart charging regulations delay |
| `exportmargin` | W, 0 to 10000 in steps of 50 | Set the export margin (app login) |
| `unlock` | | Allow the current charge session on a locked Zappi |

```bash
myenergi zappi mode eco+
myenergi zappi boost 5
myenergi zappi smart-boost 10 07:00
myenergi zappi exportmargin 100
```

## `myenergi eddi`

| Action | Arguments | What it does |
| --- | --- | --- |
| `show` | | Print all settings and readings |
| `energy` | | Print the energy used today in kWh |
| `mode` | `normal` or `stopped` | Set the operating mode |
| `boost` | target, minutes | Boost `heater1`, `heater2`, `relay1` or `relay2`. 0 minutes cancels the boost |
| `heaterpriority` | `heater1` or `heater2` | Choose which heater goes first |
| `priority` | number | Set the device priority |

```bash
myenergi eddi boost heater1 30
myenergi eddi heaterpriority heater2
```

## `myenergi harvi`

| Action | What it does |
| --- | --- |
| `show` | Print the power of each CT clamp |

## `myenergi libbi`

| Action | Arguments | What it does |
| --- | --- | --- |
| `show` | | Print all settings and readings, with the app login values if you are logged in |
| `energy` | | Print the energy used today in kWh |
| `mode` | `normal`, `stopped` or `export` | Set the operating mode |
| `priority` | number | Set the device priority |
| `chargefromgrid` | `true` or `false` | Allow charging from the grid (app login) |
| `chargetarget` | Wh | Set the charge target, for example `10200` (app login) |
| `exportmargin` | W, 0 to 10000 in steps of 50 | Set the export margin (app login) |

```bash
myenergi libbi mode normal
myenergi libbi chargefromgrid false
myenergi libbi chargetarget 10200
myenergi libbi exportmargin 100
```

## Good to know

- "Today" starts at midnight UTC, not local time.
- `show` has no energy of today. Use `energy` or `overview` for that.
- `energy` prints kWh, but `--json energy` prints the raw rows in joules. See [Backend APIs](api.md#energy-history).
- An action that fails exits with code 1, so scripts can check for it.
- An action that succeeds was accepted by myenergi. Run `show` to see whether the device did it.

## Troubleshooting

| Message | What to do |
| --- | --- |
| `Wrong username or password` | Check the hub serial number and API key. The API key is not your app password |
| `Wrong app email or password` | The app email or password is wrong, or the app login needs attention. Correct it, or add `--skip-oauth` |
| `an app login is needed` | Add `app_email` and `app_password` |
| `COMMAND_REFUSED_...` | The hub refused the action. Check the serial number after `-s` |
| `TimeoutException`, `CONNECTION_ERROR`, `DIRECTOR_UNREACHABLE` | Check your internet connection and whether the myenergi app works, then try again |
