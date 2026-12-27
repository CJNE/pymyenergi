# Library

pymyenergi is an async library built on [httpx](https://www.python-httpx.org). It needs Python 3.12 or newer and is fully typed (`py.typed`). Device properties return the type they declare: a value myenergi sends in another type is converted when nothing is lost (`"5"` to `5`, `"False"` to `False`) and is `None` otherwise. `data` stays the raw reply.

| Class | Import from | Purpose |
| --- | --- | --- |
| `Connection` | `pymyenergi.connection` | Logs in and sends requests |
| `MyenergiClient` | `pymyenergi.client` | Finds all devices and adds up site totals |
| `Zappi`, `Eddi`, `Harvi`, `Libbi` | `pymyenergi.zappi` and so on | One device each |
| `Hub` | `pymyenergi.hub` | Energy provider and tariff of the hub, as `client.hub` |

## Connection

```python
Connection(
    username,
    password,
    app_password=None,
    app_email=None,
    timeout=20,
    asyncClient=None,
    lazy_app_login=False,
)
```

| Argument | Meaning |
| --- | --- |
| `username`, `password` | Hub serial number and API key |
| `app_password`, `app_email` | Optional app login. Pass them by name: the password comes first |
| `timeout` | Seconds to wait for each request |
| `asyncClient` | Your own `httpx.AsyncClient`. Without it, the connection makes one |
| `lazy_app_login` | Sign in to the app at the first app request (or `checkAndUpdateToken()`) instead of at creation |

If you pass your own client, you close it. Otherwise close it when you are done: `await conn.close()`.

**With an app login, creating a `Connection` logs in at once and blocks.** In async code, run it in a thread:

```python
conn = await asyncio.to_thread(
    Connection, serial, api_key, app_password=password, app_email=email
)
```

[Hub](#hub) needs no other login steps: before its first request it finds the location, which a guest account must send with every request. For a guest account, call `await conn.discoverLocations()` yourself before `client.refresh()` reads the app settings of a Libbi, or before you send your own account API requests. `client.refresh_app_settings()` does it for you.

With `lazy_app_login=True` creating the connection does not block, and a failing app login only affects app requests. A Libbi then reports its app settings as `None`. A refused app password is sent once: later app requests raise `WrongAppCredentials` without trying it again, so make a new `Connection` after the user changes it.

`has_app_login` tells whether the connection has an app login.

After that, app requests renew the login token when needed. The library does not store tokens or credentials.

`get`, `post`, `put` and `delete` send a request to the hub API, or to the account API with `oauth=True`. `trpc_get` and `trpc_post` use the app API. See [Backend APIs](api.md).

## MyenergiClient

```python
client = MyenergiClient(conn)
await client.refresh()  # read all devices
await client.refresh_history_today()  # read today's energy
print(client.power_grid, client.energy_imported)
```

| Method | What it does |
| --- | --- |
| `refresh()` | Read all devices, and the app settings when there is an app login |
| `refresh_app_settings()` | Read only the app settings of all devices, at most once every 5 minutes. Does nothing without the app login |
| `refresh_history_today()` | Read energy since midnight UTC. If one device fails, the others are still read and the error is raised afterwards |
| `refresh_history(from_date, how_long, resolution)` | Read energy from a UTC date, for a number of `"hour"` or `"minute"` steps |
| `get_devices(kind="all", refresh=True)` | Refresh, then return the devices. `refresh=False` uses the last data |
| `get_devices_sync(kind="all")` | Return the devices of the last refresh |
| `get_power_totals()` | Return all site totals as a dictionary, by clamp type (the `CT_` constants of `pymyenergi`, such as `CT_STORAGE`), with the grid voltage and frequency |

`MyenergiClient(conn, read_export_margin=False)` leaves the export margin out. With an app login, `refresh()` otherwise asks the app server for it once every 5 minutes per Zappi and Libbi, and every device waits for the answer.

`MyenergiClient(conn, read_app_settings=False)` leaves all app settings out of `refresh()`: the export margin, and the charge target and charging from the grid of a Libbi. Call `refresh_app_settings()` when it suits you, for example in the background. A slow app server then does not delay the devices.

A device that is missing from a reply is kept, with its last values, and updated again when it returns. `missing_since` tells since when. After 5 minutes its values are left out of the site totals. Keeping the device is on purpose: Home Assistant and other callers hold on to the device object. A device you remove for good is gone after a restart.

`client.hub` is the [Hub](#hub), which holds the tariff. `refresh()` does not read it.

| Property | Meaning |
| --- | --- |
| `site_name`, `serial_number`, `firmware_version` | About the hub |
| `power_grid` | Grid power in W. Positive is import, negative is export |
| `power_generation`, `power_charging`, `power_battery` | Site power in W |
| `consumption_home` | Generation + grid + battery - charging, in W |
| `voltage_grid`, `frequency_grid` | V and Hz |
| `energy_imported`, `energy_exported`, `energy_generated`, `energy_green` | kWh over the history period, from the vhub device (otherwise the first one). `None` when that device could not be read for a new period |

Grid and generation power are the values the device itself reports. Only when it reports none are the CT clamps added up.

Device objects are kept between refreshes, so you can hold on to them.

## Devices

Get devices from the client, or make one yourself when you know the serial number:

```python
zappi = Zappi(conn, 16042300)
await zappi.refresh()
```

### All devices

| Name | Meaning |
| --- | --- |
| `kind`, `name`, `serial_number`, `firmware_version` | About the device. `name` is only set by the client |
| `data` | The raw API reply |
| `ct1`, `ct2`, `ct3` | CT clamps, each with `name`, `power` (W) and `phase`. Zappi, Eddi+ and Libbi also have `ct4` to `ct6` |
| `clamps` | All clamps of the device in a list, CT1 first |
| `ct_groups` | Power added up per CT name |
| `missing_since` | UTC time since when the hub's replies leave the device out, `None` when it is there |
| `is_gone` | `True` once it has been missing for 5 minutes; its values are then left out of the site totals |
| `is_vhub_enabled` | The device has a built-in hub that is in use |
| `refresh()` | Read this device again |
| `refresh_history_data(from_date, how_long, resolution)` | Store energy in `history_data`, and `from_date` in `history_start`. A failed read leaves both as they were |
| `energy_today()` | Return today's energy in kWh, from midnight UTC |
| `app_settings()` | The device's settings as the app reads them. Needs the app login. May hold PIN codes: never log it |
| `history_energy_hours(date_from, how_long)`, `history_energy_minutes(date_from, how_long)` | Return energy over another period |

The API has no energy history for a Harvi. `energy_total` and `energy_green` (Zappi, Eddi, Libbi) are `None` until history is read.

`command_status` (Zappi, Eddi, Libbi) is what became of the last command: `Sending`, `Done` or `Failed`. After a new command it can still be about the previous one for a while.

### Zappi

| Property | Meaning |
| --- | --- |
| `status` | Paused, Charging, Boosting or Completed |
| `app_status` | Status as the myenergi app shows it, such as "EV is full". See [Detailed Zappi status](api-fields.md#detailed-zappi-status-zsh) |
| `fault` | Text of the current fault, `None` without one |
| `plugged_in`, `is_charging` | `True`, `False`, or `None` when unknown |
| `plug_status` | EV Disconnected, EV Connected, Waiting for EV, EV ready to charge, Charging or Fault |
| `charge_mode` | Fast, Eco, Eco+ or Stopped |
| `charge_modes` | The modes this charger has: those four, or Fast and Eco+ on a Zappi 3 |
| `is_zappi_3` | `True` for a Zappi 3, told by its firmware version (`5500S...`) |
| `charge_added` | kWh added this session |
| `num_phases` | Phase setting: `1`, `3` or `auto` |
| `priority`, `minimum_green_level` | Priority, and minimum green level in % |
| `locked`, `lock_when_pluggedin`, `lock_when_unplugged`, `charge_when_locked`, `charge_session_allowed` | Lock settings |
| `active_boost` | `"Manual"`, `"Smart"`, `"Timer"` or `"None"`. `None` when unknown |
| `boost_amount`, `smart_boost_amount`, `smart_boost_start_hour`, `smart_boost_start_minute` | Boost settings. Amounts in kWh. The smart boost hour and minute are when it must be ready, despite their names |
| `power_grid`, `power_generated`, `supply_voltage`, `supply_frequency` | W, W, V and Hz |
| `smartregs_charge_delay`, `being_tampered_with`, `update_available` | Smart charging delay, cover removed, firmware update |
| `export_margin` | W, or `None` without the app login. Call `refresh_extra()` first if you made the device yourself |

| Method | What it does |
| --- | --- |
| `set_charge_mode(mode)`, `stop_charge()` | Change the mode, or stop |
| `start_boost(kwh)`, `stop_boost()` | Start or stop a boost. `start_boost()` returns `False` unless in Eco or Eco+ |
| `start_smart_boost(kwh, "07:00")` | Boost, ready by a time |
| `set_minimum_green_level(percent)`, `set_priority(number)`, `set_phase_setting("1", "3" or "auto")` | Change a setting |
| `set_battery_discharge(True or False)` | Let a Libbi supply the Zappi. `battery_discharge_enabled` reads it |
| `unlock()` | Allow the current charge session |
| `cancel_smartregs_charge_delay()` | Cancel the smart charging delay |
| `set_export_margin(watts)` | 0 to 10000 in steps of 50. Needs the app login |

Methods that take a number, also on the Eddi and Libbi, take an `int`. Convert text or a `float` before calling.

A Zappi 3 [accepts some commands and ignores them](https://github.com/CJNE/ha-myenergi/issues/944). The library does not send those, and raises `UnsupportedCommand`: changing the mode, stopping, starting or stopping a boost or smart boost, and the phase setting. Asking for the mode it is already in succeeds. Controlling a Zappi 3 is not supported yet.

### Eddi

| Property | Meaning |
| --- | --- |
| `status` | Paused, Diverting, Boosting, Max temp reached or Stopped |
| `active_heater`, `heater_priority`, `priority` | Heater 1 or 2, and device priority |
| `temp_1`, `temp_2`, `temp_name_1`, `temp_name_2` | Probe temperatures in °C (-1 is no probe) and names |
| `is_boosting`, `remaining_boost_time` | Boost state |
| `consumed_session` | kWh this session |
| `power_grid`, `power_generated`, `supply_voltage`, `supply_frequency` | W, W, V and Hz |

| Method | What it does |
| --- | --- |
| `set_operating_mode("Normal" or "Stopped")` | Change the mode |
| `manual_boost(target, minutes)` | Boost `heater1`, `heater2`, `relay1` or `relay2`. 0 minutes cancels |
| `set_heater_priority(target)`, `set_priority(number)` | Change a priority |

### Harvi

A Harvi only measures: read `ct1`, `ct2` and `ct3`.

### Libbi

| Property | Meaning |
| --- | --- |
| `status` | Such as Idle, Charging, Discharging or a fault name |
| `local_mode`, `get_mode_description(mode)` | Mode as the API names it, and its readable name |
| `state_of_charge`, `battery_size`, `inverter_size` | %, kWh and kW |
| `battery_charge`, `battery_discharge`, `grid_import`, `grid_export`, `generated` | kWh from history |
| `charge_from_grid`, `charge_target` | App login only. The target is **read in kWh** |
| `export_margin` | W, or `None` without the app login. Call `refresh_extra()` first if you made the device yourself |

| Method | What it does |
| --- | --- |
| `set_operating_mode("Normal", "Stopped" or "Export")`, `set_priority(number)` | Change a setting |
| `set_charge_from_grid(bool)` | Needs the app login |
| `set_charge_target(wh)` | Needs the app login. The target is **set in Wh** |
| `set_export_margin(watts)` | 0 to 10000 in steps of 50. Needs the app login |

## Hub

The energy provider and tariff. They need the app login and are read only when you ask, because they rarely change.

```python
await client.hub.refresh_tariff()
print(client.hub.energy_provider)
print(await client.hub.get_tariff())
```

| Name | Meaning |
| --- | --- |
| `refresh_tariff()` | Read the provider and tariff. Does nothing without the app login |
| `energy_provider` | The provider reply, with `energyProvider` and `tariffName` |
| `energy_setup`, `energy_setup_id` | The raw tariff and its id. `None` when no tariff is set up |
| `get_tariff()` | The tariff in the [Tariff format](cli.md#tariff-format), or `None` |
| `show_tariff()` | Provider and tariff as readable text |

For callers that handle the account themselves, these pass the app API's data through unchanged. They need the app login:

| Method | What it does |
| --- | --- |
| `account_hubs()` | The account's hubs. Holds `hubPassword`: never log it |
| `hubs_and_devices()` | The account's hubs with their devices, as the app lists them |
| `libbi_components(serial)` | The parts of a Libbi, such as batteries |
| `locations()` | Locations with address and energy setup |
| `energy_providers(country_code)` | Suppliers and tariffs on offer |
| `current_provider(hub_id)` | Supplier and tariff of a hub |
| `price_schedules(hub_id)` | Stored price schedules |
| `price_intervals(hub_id, day)` | Half-hour prices of a day, also for a dynamic tariff |

With several hubs on one account, the first one is used. You can also make `Hub(conn)` yourself.

### Prices of a day

`pymyenergi.tariff` turns the replies above into one list of half hours, for a fixed and a dynamic tariff:

```python
from zoneinfo import ZoneInfo
from pymyenergi.tariff import prices_from_intervals, prices_from_schedules

timezone = ZoneInfo("Europe/Amsterdam")
schedules = await hub.price_schedules(hub_id)
if schedules:
    prices = prices_from_schedules(schedules, day, timezone)
else:
    reply = await hub.price_intervals(hub_id, day)
    prices = prices_from_intervals(reply, day, timezone)
```

Each price has a `start` and `end` with their UTC offset, and a `value` as myenergi sends it. Prices are per half hour. `day` is a date or a `"YYYY-MM-DD"` string. A half hour without a price is left out; a reply of the wrong kind raises `MyenergiException`. When the clock changes, the day has 46 or 50 half hours.

> [!NOTE]
> The times of myenergi have no timezone and are taken as local time. How a dynamic tariff looks on a day when the clock changes was not checked.

## Return values

- A control method returns `True` when the command was sent. `False` means it was not carried out, for example without the app login.
- `True` does not confirm that the device acted. Refresh to see the result.
- A reading the API did not send is `None`. A few return an empty text or -1 where it means "none", such as `plug_status` and the Eddi temperature probes. Power is 0 only when the API sent 0.
- A status or charge mode the library does not know is `None` too. The library logs a warning with the raw value once, each time it appears. Please report it, so it can get a name.

## Errors

```python
from pymyenergi.exceptions import (
    MyenergiException,
    TimeoutException,
    UnsupportedCommand,
    WrongAppCredentials,
    WrongCredentials,
)

try:
    await client.refresh()
except WrongAppCredentials:
    ...  # ask for the app email and password
except WrongCredentials:
    ...  # ask for the API key
except MyenergiException as err:
    ...  # temporary problem (including TimeoutException), try again later
```

`WrongAppCredentials` is a `WrongCredentials`, so catch it first. `UnsupportedCommand` means the device would ignore the command, so trying again does not help. All are a `MyenergiException`, whose `message` holds the reason:

| Message | Meaning |
| --- | --- |
| `UNAUTHORIZED`, `NOT_FOUND`, `TOO_MANY_REQUESTS`, `SERVER_ERROR`, ... | HTTP status of the reply, also in `code` |
| `CONNECTION_ERROR` | No connection to the server |
| `DIRECTOR_UNREACHABLE` | The first lookup of your hub's server failed |
| `MISSING_SERVER_NAME`, `INVALID_SERVER_NAME` | The reply did not come from a myenergi server |
| `APP_LOGIN_REFUSED`, `APP_LOGIN_REFUSED: ...` | The app login needs the user: wrong password, MFA or a forced password change |
| `APP_LOGIN_ERROR: ...` | Signing in or renewing the app login failed, try again later |
| `COMMAND_REFUSED_<status>` | The hub refused a command |
| `This device does not support this command` | Raised as `UnsupportedCommand`. Nothing was sent |
| `HUB_REPLY_NOT_JSON`, `APP_REPLY_NOT_JSON`, `APP_REPLY_UNEXPECTED`, `Unexpected response from ...` | The API answered something else than expected |

The export margin of a Zappi or Libbi is optional: if reading it fails, even because the app login is refused, `refresh()` logs a warning and keeps the last value.

## Logging

The library logs to the `pymyenergi` logger. Debug logging contains serial numbers, so check it before sharing.
