# Library

pymyenergi is an async library built on [httpx](https://www.python-httpx.org). It needs Python 3.12 or newer and ships type information (`py.typed`), though not every method is annotated yet.

| Class | Import from | Purpose |
| --- | --- | --- |
| `Connection` | `pymyenergi.connection` | Logs in and sends requests |
| `MyenergiClient` | `pymyenergi.client` | Finds all devices and adds up site totals |
| `Zappi`, `Eddi`, `Harvi`, `Libbi` | `pymyenergi.zappi` and so on | One device each |
| `Hub` | `pymyenergi.hub` | Energy provider and tariff of the hub, as `client.hub` |

## How the classes fit together

```mermaid
classDiagram
    MyenergiClient --> Connection : uses
    MyenergiClient --> Hub : hub
    MyenergiClient --> BaseDevice : devices
    Hub --> Connection : uses
    BaseDevice --> Connection : uses
    BaseDevice ..> CT : creates readings
    BaseDevice <|-- Zappi
    BaseDevice <|-- Eddi
    BaseDevice <|-- Harvi
    BaseDevice <|-- Libbi
    ExportMarginMixin <|-- Zappi
    ExportMarginMixin <|-- Libbi
```

`MyenergiClient` creates its `Hub` and discovers devices using the shared `Connection`. The device classes share refresh and history methods through `BaseDevice`; Zappi and Libbi also share export-margin methods through `ExportMarginMixin`. A CT property creates a reading from the device's current data.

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

If you pass your own client, you close it. Otherwise close it when you are done: `await conn.asyncClient.aclose()`.

**With an app login, creating a `Connection` logs in at once and blocks.** In async code, run it in a thread:

```python
conn = await asyncio.to_thread(
    Connection, serial, api_key, app_password=password, app_email=email
)
await conn.discoverLocations()  # needed for guest accounts
await conn.discoverHubs()  # needed for the tariff
```

With `lazy_app_login=True` creating the connection does not block, and a failing app login only affects app requests. A Libbi then reports its app settings as `None` until they can be read.

After that, app requests renew the login token when needed. The connection keeps credentials and tokens in memory; the library does not save them to disk.

`get`, `post`, `put` and `delete` send a request to the hub API, or to the account API with `oauth=True`. `trpc_get` and `trpc_post` use the app API. See [Backend APIs](api.md).

### Hub authentication and server discovery

The hub serial and API key use HTTP Digest authentication. This diagram shows a successful request when the active server is not yet known:

```mermaid
sequenceDiagram
    participant Caller
    participant Connection
    participant Director as myenergi director
    participant Server as Active hub server
    Caller->>Connection: get hub data
    Connection->>Director: GET /cgi-jstatus-E (Digest)
    Director-->>Connection: active server in X_MYENERGI-asn
    Note over Connection: Validate and remember the server
    Connection->>Server: request data (Digest)
    Server-->>Connection: JSON response and active server header
    Connection-->>Caller: decoded response
```

Later hub requests use the remembered server. After a timeout, connection failure or server error, the next request asks the director again. A hub login refusal raises `WrongCredentials`.

### App authentication and token renewal

The optional app login is separate from the hub login. It uses AWS Cognito to obtain a token for the account and app APIs:

```mermaid
sequenceDiagram
    participant Caller
    participant Connection
    participant Cognito as AWS Cognito
    participant API as Account or app API
    alt Default app login
        Caller->>Connection: create with app credentials
        Connection->>Cognito: authenticate (blocking)
        Cognito-->>Connection: tokens
        Caller->>Connection: app request
    else Lazy app login
        Caller->>Connection: create with lazy_app_login
        Caller->>Connection: first app request
        Connection->>Cognito: authenticate in worker thread
        Cognito-->>Connection: tokens
    end
    Note over Connection: Check or renew the token before app requests
    Connection->>API: request with access token
    alt API returns 401
        API-->>Connection: 401
        Connection->>Cognito: force token renewal in worker thread
        Cognito-->>Connection: renewed token
        Connection->>API: repeat request with renewed token
        API-->>Connection: response (second 401 raises WrongAppCredentials)
    else API returns success
        API-->>Connection: JSON response
    end
    Connection-->>Caller: decoded response
```

The default login takes place during construction; use a worker thread as shown above. The lazy login and token checks performed for app requests run in a worker thread. These flows are independent: hub access does not require the app login. For retries and errors, see [Backend APIs](api.md#timeouts-retries-and-errors).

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
| `refresh_history_today()` | Read energy since midnight UTC |
| `refresh_history(from_date, how_long, resolution)` | Read energy from a UTC date, for a number of `"hour"` or `"minute"` steps |
| `get_devices(kind="all", refresh=True)` | Refresh, then return the devices. `refresh=False` uses the last data |
| `get_devices_sync(kind="all")` | Return the devices of the last refresh |
| `get_power_totals()` | Return all site totals as a dictionary |

### Refreshing a site

```mermaid
sequenceDiagram
    participant Caller
    participant Client as MyenergiClient
    participant Connection
    participant HubAPI as Hub API
    participant Device as Zappi or Libbi
    Caller->>Client: refresh()
    opt Names not yet cached
        Client->>Connection: get device and site names
        Connection->>HubAPI: GET /cgi-get-app-key-
        HubAPI-->>Connection: names
        Connection-->>Client: names
    end
    Client->>Connection: get device status
    Connection->>HubAPI: GET /cgi-jstatus-*
    HubAPI-->>Connection: device data
    Connection-->>Client: device data
    Note over Client: Create or update retained device objects
    loop Each Zappi and Libbi
        Client->>Device: refresh_extra() for each Zappi and Libbi
        Note over Device: If app credentials are supplied, read settings through Connection
    end
    Note over Client: Calculate current site totals
    Client-->>Caller: refresh complete
```

History is a separate operation: `refresh_history()` reads each Zappi, Eddi and Libbi in turn, skips Harvi and then calculates the history totals.

A device that is missing from a reply is kept, with its last values, and updated again when it returns. This is on purpose: Home Assistant and other callers hold on to the device object. A device you remove for good is gone after a restart.

`client.hub` is the [Hub](#hub), which holds the tariff. `refresh()` does not read it.

| Property | Meaning |
| --- | --- |
| `site_name`, `serial_number`, `firmware_version` | About the hub |
| `power_grid` | Grid power in W. Positive is import, negative is export |
| `power_generation`, `power_charging`, `power_battery` | Site power in W |
| `consumption_home` | Generation + grid + battery - charging, in W |
| `voltage_grid`, `frequency_grid` | V and Hz |
| `energy_imported`, `energy_exported`, `energy_generated`, `energy_green` | kWh over the history period |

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
| `ct1`, `ct2`, `ct3` | CT clamps, each with `name`, `power` (W) and `phase`. Zappi and Libbi also have `ct4` to `ct6` |
| `ct_groups` | Power added up per CT name |
| `refresh()` | Read this device again |
| `refresh_history_data(from_date, how_long, resolution)` | Store energy in `history_data` |
| `energy_today()` | Return today's energy in kWh, from midnight UTC |
| `history_energy_hours(date_from, how_long)`, `history_energy_minutes(date_from, how_long)` | Return energy over another period |

The API has no energy history for a Harvi. `energy_total` and `energy_green` (Zappi, Eddi, Libbi) are 0 until history is read.

### Zappi

| Property | Meaning |
| --- | --- |
| `status` | Paused, Charging, Boosting or Completed |
| `plug_status` | EV Disconnected, EV Connected, Waiting for EV, EV ready to charge, Charging or Fault |
| `charge_mode` | Fast, Eco, Eco+ or Stopped |
| `charge_added` | kWh added this session |
| `num_phases` | Phase setting: `1`, `3` or `auto` |
| `priority`, `minimum_green_level` | Priority, and minimum green level in % |
| `locked`, `lock_when_pluggedin`, `lock_when_unplugged`, `charge_when_locked`, `charge_session_allowed` | Lock settings |
| `boost_amount`, `smart_boost_amount`, `smart_boost_start_hour`, `smart_boost_start_minute` | Boost settings. Amounts in kWh |
| `power_grid`, `power_generated`, `supply_voltage`, `supply_frequency` | W, W, V and Hz |
| `smartregs_charge_delay`, `being_tampered_with`, `update_available` | Smart charging delay, cover removed, firmware update |
| `export_margin` | W, or `None` without the app login. Call `refresh_extra()` first if you made the device yourself |

| Method | What it does |
| --- | --- |
| `set_charge_mode(mode)`, `stop_charge()` | Change the mode, or stop |
| `start_boost(kwh)`, `stop_boost()` | Boost. Returns `False` unless in Eco or Eco+ |
| `start_smart_boost(kwh, "07:00")` | Boost, ready by a time |
| `set_minimum_green_level(percent)`, `set_priority(number)`, `set_phase_setting("1", "3" or "auto")` | Change a setting |
| `unlock()` | Allow the current charge session |
| `cancel_smartregs_charge_delay()` | Cancel the smart charging delay |
| `set_export_margin(watts)` | 0 to 10000 in steps of 50. Needs the app login |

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
| `set_tariff(json_text)` | Replace the whole tariff. Returns `False` if the text is not valid or there is no tariff yet |
| `show_tariff()` | Provider and tariff as readable text |

For callers that handle the account themselves, these pass the app API's data through unchanged. They need the app login:

| Method | What it does |
| --- | --- |
| `account_hubs()` | The account's hubs. Holds `hubPassword`: never log it |
| `locations()` | Locations with address and energy setup |
| `energy_providers(country_code)` | Suppliers and tariffs on offer |
| `current_provider(hub_id)` | Supplier and tariff of a hub |
| `price_schedules(hub_id)` | Stored price schedules |
| `save_price_schedules(schedules)` | Replace them; returns the server's reply |
| `save_location(address, energy_setup)` | Save supplier and tariff; returns the server's reply |

With several hubs on one account, the first one is used. You can also make `Hub(conn)` yourself.

## Return values

- A control method returns `True` when the command was sent. `False` means it was not carried out, for example without the app login.
- `True` does not confirm that the device acted. Refresh to see the result.
- A status or charge mode the library does not know is `None`. The API can add values at any time.

## Errors

```python
from pymyenergi.exceptions import (
    MyenergiException,
    TimeoutException,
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

`WrongAppCredentials` is a `WrongCredentials`, so catch it first. All are a `MyenergiException`, whose `message` holds the reason:

| Message | Meaning |
| --- | --- |
| `UNAUTHORIZED`, `NOT_FOUND`, `TOO_MANY_REQUESTS`, `SERVER_ERROR`, ... | HTTP status of the reply, also in `code` |
| `CONNECTION_ERROR` | No connection to the server |
| `DIRECTOR_UNREACHABLE` | The first lookup of your hub's server failed |
| `MISSING_SERVER_NAME`, `INVALID_SERVER_NAME` | The reply did not come from a myenergi server |
| `APP_LOGIN_REFUSED`, `APP_LOGIN_ERROR: ...` | Renewing the app login failed |
| `APP_REPLY_NOT_JSON`, `APP_REPLY_UNEXPECTED`, `Unexpected response from ...` | The API answered something else than expected |

An app login refusal during construction raises `WrongAppCredentials`. A hub reply that is not JSON raises `MyenergiException` with `HUB_REPLY_NOT_JSON`.

The export margin of a Zappi or Libbi is optional: if reading it fails, even because the app login is refused, `refresh()` logs a warning and keeps the last value.

## Logging

The library logs to the `pymyenergi` logger. Debug logging can contain serial numbers and guest invitation IDs, so remove private information before sharing it.
