# Backend APIs

The endpoints of the three myenergi APIs that pymyenergi talks to. To use the library, you only need [Library](library.md). For the fields and codes in the replies, see [Reply fields and codes](api-fields.md).

| API | Base URL | Login | Used for |
| --- | --- | --- | --- |
| [Hub API](#hub-api) | `https://s18.myenergi.net` (differs per hub) | Hub serial and API key | All devices and most controls |
| [Account API](#account-api) | `https://myaccount.myenergi.com` | App login | Tariff and Libbi settings |
| [App API](#app-api) | `https://app-api.s18.myenergi.net` | App login | Export margin |

> [!NOTE]
> myenergi does not document these APIs and can change them without warning. This page is based on real replies, the myenergi app and website, and [community notes](https://github.com/twonk/MyEnergi-App-Api). Not every endpoint was tried on a real account or device.

**On this page**

- [Hub API](#hub-api): [authentication](#hub-authentication), [read endpoints](#read-endpoints), [commands](#commands), [other endpoints](#other-hub-endpoints)
- [Account API](#account-api): [authentication](#account-authentication), [endpoints](#account-endpoints), [prices and graphs](#prices-and-graphs), [saving a tariff](#saving-supplier-and-tariff), [charge schedules](#charge-schedules)
- [App API](#app-api): [read settings](#read-device-settings), [change settings](#change-device-settings), [other procedures](#other-app-procedures)
- [Timeouts, retries and errors](#timeouts-retries-and-errors)

**Placeholders**

| Placeholder | Meaning |
| --- | --- |
| `<serial>` | Serial number of the device, such as `16042300` |
| `<id>` | Kind letter and serial number, such as `Z16042300`. `Z` is Zappi, `E` Eddi, `H` Harvi, `L` Libbi |
| `<hubId>` | Number of the hub in the account API. Not its serial number: read it from `GET /api/Product/UserHubsAndDevices` |

## Hub API

### Hub authentication

HTTP Digest, with the hub serial number as username and the API key as password. To try it, let `curl` ask for the API key:

```bash
curl --digest --user HUB_SERIAL 'https://s18.myenergi.net/cgi-jstatus-*'
```

Your hub can be on another server than `s18`. The library finds it like this:

1. It asks `https://director.myenergi.net/cgi-jstatus-E`.
2. The reply header `X_MYENERGI-asn` names the server, for example `s18.myenergi.net`.
3. Later requests go to that server. Every reply repeats the header, so the library follows when a hub moves.
4. After a timeout, a lost connection or a server error, it asks the director again. When the director gives no server, the library keeps the one it had.

Only names under `myenergi.net` are accepted, because that server receives the login.

### Read endpoints

All hub requests are `GET`.

| Endpoint | Returns |
| --- | --- |
| [`/cgi-jstatus-*`](#device-status) | Status of all devices |
| [`/cgi-jstatus-<id>`](#device-status) | Status of one device |
| [`/cgi-jdayhour-<id>-...`](#energy-history) | Energy per hour |
| [`/cgi-jday-<id>-...`](#energy-history) | Energy per minute |
| [`/cgi-boost-time-<id>`](#boost-timers) | Boost timers |
| [`/cgi-get-app-key-`](#names) | Names of the site and devices |
| [`/cgi-set-heater-priority-E<serial>`](#heater-priority) | Heater priority of an Eddi |

#### Device status

```
GET /cgi-jstatus-*
GET /cgi-jstatus-<id>
```

The first returns all devices, grouped by kind, plus the server (`asn`) and hub firmware (`fwv`). Shortened example:

```json
[
  { "eddi": [{ "sno": 10088800, "sta": 1, "grd": 4429 }] },
  { "zappi": [{ "sno": 16042300, "sta": 1, "zmo": 1, "pst": "B2" }] },
  { "asn": "s18.myenergi.net", "fwv": "3401S3077" }
]
```

The second returns one device: `{"zappi": [{...}]}`.

See [Device status fields](api-fields.md#device-status-fields).

#### Energy history

```
GET /cgi-jdayhour-<id>-<year>-<month>-<day>-<hour>-<hours>
GET /cgi-jday-<id>-<year>-<month>-<day>-<hour>-0-<minutes>
```

| Part | Meaning |
| --- | --- |
| `<year>-<month>-<day>-<hour>` | Start, in UTC, without leading zeros. January is 1 |
| `0` | Start minute. The library always sends 0 |
| `<hours>` or `<minutes>` | How much to return, such as 24 hours or 1440 minutes |

A Harvi has no history. The key in the reply is `U` and the serial number, whatever the kind of device:

```json
{
  "U16042300": [
    { "yr": 2021, "mon": 8, "dom": 26, "dow": "Thu", "hr": 10, "imp": 939840, "gep": 252900 }
  ]
}
```

See [Energy history fields](api-fields.md#energy-history-fields).

#### Boost timers

```
GET /cgi-boost-time-<id>
```

The library reads this for the Zappi only, into `boost_data`.

```json
{
  "boost_times": [
    { "slt": 11, "bsh": 14, "bsm": 0, "bdh": 0, "bdm": 15, "bdd": "01111111" }
  ]
}
```

See [Boost timer fields](api-fields.md#boost-timer-fields).

#### Names

```
GET /cgi-get-app-key-
```

```json
{
  "H<hub serial>": [
    { "key": "siteName", "val": "Home" },
    { "key": "Z16042300", "val": "Garage" }
  ]
}
```

#### Heater priority

```
GET /cgi-set-heater-priority-E<serial>
```

Without values, this [command](#eddi) only reads. `hpri` is the heater that goes first and `cpm` the check period in minutes.

```json
{ "hpri": 1, "cpm": 15 }
```

### Commands

Commands are also `GET` requests. The hub answers before the device acts:

```json
{ "status": 0, "statustext": "", "asn": "s18.myenergi.net" }
```

A refused command is HTTP 200 too, with a `status` other than 0:

```json
{ "status": "-12", "statustext": "" }
```

The library then raises `MyenergiException` with the message `COMMAND_REFUSED_<status>`. Our best assumption is that every command answers like this, but only replies to the Zappi mode command have been recorded. If you have an Eddi or Libbi, please [help confirm](#help-confirm-the-commands) it.

Whether the device carried it out shows later in the status field [`cmt`](api-fields.md#command-result-cmt). The library gives it as `command_status`, but does not wait for it.

#### Zappi

| Endpoint | What it does | Library |
| --- | --- | --- |
| `/cgi-zappi-mode-Z<serial>-<mode>-0-0-0000` | Set the [charge mode](api-fields.md#charge-mode-zmo) | `set_charge_mode()`, `stop_charge()` |
| `/cgi-zappi-mode-Z<serial>-0-10-<kWh>-0000` | Start a boost, in whole kWh. The library only sends it in Eco or Eco+ | `start_boost()` |
| `/cgi-zappi-mode-Z<serial>-0-11-<kWh>-<HHMM>` | Start a smart boost, in whole kWh, ready by a time such as `0700` | `start_smart_boost()` |
| `/cgi-zappi-mode-Z<serial>-0-2-0-0000` | Stop the boost | `stop_boost()` |
| `/cgi-set-min-green-Z<serial>-<percent>` | Set the minimum green level, 0 to 100 | `set_minimum_green_level()` |
| `/cgi-batt-discharge-Z<serial>-<state>` | Let a Libbi supply the Zappi: `true` or `false`, as the myenergi app sends it | `set_battery_discharge()` |
| `/cgi-zappi-phase-setting-Z<serial>-<setting>` | Set the phases: 0 one, 1 three, 2 automatic | `set_phase_setting()` |
| `/cgi-jlock-<serial>-00000010` | Unlock for this session. No kind letter | `unlock()` |
| `/cgi-cancel-smartregs-charge-delay-Z<serial>` | Cancel the smart charging regulations delay | `cancel_smartregs_charge_delay()` |
| `/cgi-set-priority-Z<serial>-<priority>` | Set the device priority | `set_priority()` |

A Zappi 3 is [reported](https://github.com/CJNE/ha-myenergi/issues/944) to accept the mode command and ignore it, so the library does not send it to one.

#### Eddi

| Endpoint | What it does | Library |
| --- | --- | --- |
| `/cgi-eddi-mode-E<serial>-<mode>` | Set the mode: 0 Stopped, 1 Normal | `set_operating_mode()` |
| `/cgi-eddi-boost-E<serial>-10-<target>-<minutes>` | Start a boost. Target 1 or 2 is a heater, 11 or 12 a relay | `manual_boost()` |
| `/cgi-eddi-boost-E<serial>-1-<target>-0` | Cancel the boost | `manual_boost()` with 0 minutes |
| `/cgi-set-heater-priority-E<serial>-<target>-<cpm>` | Set the heater priority. Send back the `cpm` that was read | `set_heater_priority()` |
| `/cgi-set-priority-E<serial>-<priority>` | Set the device priority | `set_priority()` |

#### Libbi

| Endpoint | What it does | Library |
| --- | --- | --- |
| `/cgi-libbi-mode-L<serial>-<mode>` | Set the mode: 0 Stopped, 1 Normal, 5 Export | `set_operating_mode()` |
| `/cgi-set-priority-L<serial>-<priority>` | Set the device priority | `set_priority()` |

### Other hub endpoints

The library does not use these, and this project never tried them.

| Endpoint | What it does |
| --- | --- |
| `/cgi-jhour-<id>-<year>-<month>-<day>-<hour>` | Read the energy of one hour |
| `/cgi-boost-time-<id>-<slot>-<start>-<duration>-<days>` | Set a boost timer. Start and duration are in minutes, days as in `bdd` |
| `/cgi-jlock-<serial>-01000000` | Allow charging on a locked Zappi |
| `/cgi-batt-discharge-E<serial>-<state>` | Let a Libbi supply an Eddi. Not [confirmed](#help-confirm-the-commands) |
| `/cgi-set-app-key-<key>=<value>` | Store a name |

#### Help confirm the commands

These are our best assumptions. Please check one only if you would use the command anyway, and [open an issue](https://github.com/CJNE/pymyenergi/issues/new/choose) with what you saw. Leave out serial numbers.

| Command | Our assumption | What to check |
| --- | --- | --- |
| Eddi and Libbi commands | They answer with `status`, like the Zappi | The line `Command reply status` with `myenergi --debug` |
| `/cgi-batt-discharge-E<serial>-<state>` | The Eddi carries it out. A Zappi v2 does | The value of `batteryDischargeEnabled` before and after |
| `/cgi-zappi-mode-...` on a Zappi 3 | Accepted, but ignored | Whether the mode in the app changes |

The app also has commands to register a hub and install firmware. They are not listed, because they can break an installation.

## Account API

### Account authentication

The login is the email and password of the myenergi app. The library logs in to myenergi's AWS Cognito user pool (region `eu-west-2`) with [pycognito](https://pypi.org/project/pycognito/) and sends the access token as `Authorization: Bearer <token>`.

**Guest accounts.** If you were invited to someone else's location, the library adds `invitationId=<id>` to each request. For your own location leave the parameter out: an empty `invitationId` is refused with HTTP 400 on `Hubs/EnergyProvider` and `GetDualTariffEnergyPrices`.

### Account endpoints

Replies are wrapped in `content`:

```json
{ "status": true, "message": "", "field": "", "content": {} }
```

"Checked" means tried with an owner account in the Netherlands in December 2026. Guest accounts were not checked.

| Request | Used for | Checked |
| --- | --- | --- |
| `GET /api/Location` | Locations with address and `energySetup`; find a guest invitation | Yes |
| `GET /api/Product/UserHubsAndDevices` | Hubs with their devices; the hub id is `content.hubs[0].hub.id` | Yes |
| `GET /api/AccountAccess/Hubs` | Hubs, their shares and devices | Yes |
| `GET /api/AccountAccess/Hubs/EnergyProvider?hubId=<hubId>` | Energy provider and tariff name | Yes |
| `GET /api/EnergySetup/GetDualTariffEnergyPrices?hubId=<hubId>` | Tariff prices; empty when none are stored, as for a dynamic tariff | Yes |
| `GET /api/EnergySetup/GetEnergyProviders?countryCode=<code>` | Every supplier and tariff on offer | Yes |
| `PUT /api/Location` | Save address, supplier and tariff (not used by the library) | Yes, only with unchanged values |
| `POST /api/EnergySetup/SaveDualTariffEnergyPrices` | Replace all tariff prices (not used by the library) | No |
| `GET /api/EnergySetup/GetBestPriceIntervalsGraph?hubId=<hubId>&dateOfTariff=<YYYY-MM-DD>` | Half-hourly prices of a day, also for a dynamic tariff | Yes |
| `POST /api/Graphs/DevicesOfHubData` | Energy rows for the website's graphs; reads only, although it is a `POST` (not used by the library) | Yes |
| `GET /api/AccountAccess/LibbiComponents?serialNo=<serial>` | The parts of a Libbi, such as batteries | No |
| `GET /api/AccountAccess/LibbiMode?serialNo=<serial>` | Read charge from grid. `content` is `{"<serial>": true}` | No |
| `PUT /api/AccountAccess/LibbiMode?chargeFromGrid=<true or false>&serialNo=<serial>` | Set charge from grid | No |
| `GET /api/AccountAccess/<serial>/LibbiChargeSetup` | Read the charge target (`energyTarget`, in Wh) | No |
| `PUT /api/AccountAccess/<serial>/TargetEnergy?targetEnergy=<Wh>` | Set the charge target | No |

The library methods for these requests are in [Hub](library.md#hub) and [Libbi](library.md#libbi).

> [!WARNING]
> The reply of `/api/AccountAccess/Hubs` contains the hub password. Never log or share it.

In `EnergyProvider` and `GetEnergyProviders`, flags such as `isEconomy`, `isFlexible` and `isEntsoe` are the strings `"True"` and `"False"`. In `energySetup` of `/api/Location` they are booleans.

### Prices and graphs

`GetBestPriceIntervalsGraph` answers with `energyPrices`, 48 entries of `valueWithoutVAT`, `valueWithVAT`, `validFrom` and `validTo`, plus `fromInterval1`, `toInterval1` and `currency`. It is empty for a day whose prices are not out yet.

`DevicesOfHubData` takes `{"hubId": ..., "dayTimestampsUtc": [<milliseconds of local midnight>]}` and answers with `content`, holding the rows per minute for each device serial number.

### Saving supplier and tariff

> [!NOTE]
> The fields come from the website's code. Saving was tried once, with unchanged values. Changing to another tariff was not tried.

`PUT /api/Location` (the website uses `POST` when there is no location yet) with `address` and `energySetup`.

| Object | Fields the website sends |
| --- | --- |
| `address` | `id`, `addressLine1`, `addressLine2`, `city`, `region`, `postalCode`, `country`, `countryCode`, `siteName`, `currency`, `shouldValidateAddress` (false when the address is unchanged) |
| `energySetup` | `id`, `energyProviderId` (the `guid` of the provider row), `energyProvider`, `energyTariff`, `isEconomy`, `airSourceHeatPump`, `groundSourceHeatPump`, `electricStorageHeating`, `solarPanels`, `windTurbine`, `hydroelectric`, `otherElectricHeating`, `otherGeneration`, `tariffExpirationDate`, `maxPowerOutput` (can be left out) |

The website fills these from the stored values, so send back what `GET /api/Location` returned and change only what you mean to change. It does not send `isFlexible`, `isEntsoe`, `isEV`, `isGreen`, `isActive` or `hasBattery`; what the server does with them is unknown.

A save failed when the HTTP status is 300 or higher, or `status` is false; `message` holds the reason.

### Saving tariff prices

`POST /api/EnergySetup/SaveDualTariffEnergyPrices` with a list that replaces all stored prices:

```json
[{ "days": [1], "energySetupId": "...", "tariffs": [{ "price": 7, "fromMinutes": 0, "toMinutes": 1440 }] }]
```

| Field | Meaning |
| --- | --- |
| `days` | 0 is Sunday, 6 is Saturday |
| `energySetupId` | From `GET /api/EnergySetup/GetDualTariffEnergyPrices` |
| `price` | Price in this period |
| `fromMinutes`, `toMinutes` | Start and end, in minutes after midnight |

On success `status` is true and `content` holds the schedules. Saving prices was not tried.

### Charge schedules

Not used by the library, and taken from [community notes](https://github.com/twonk/MyEnergi-App-Api#account-chargeschedules-api). The website uses these for its schedules page.

| Request | Used for |
| --- | --- |
| `GET /api/ChargeSchedules/GetAllSchedules` | Schedules per Zappi: `scheduleCharges`, `budgetCharges` and `singleCharges` |
| `GET /api/Vehicle/UserVehicles` | Vehicle profiles, with `batterySize` (kWh) and `chargeRate` (kW) |
| `POST /api/ChargeSchedules/SaveSchedules` | Replace all schedules of one type on one Zappi |

## App API

The newer backend of the myenergi app, a [tRPC](https://trpc.io) API. It uses the same token as the account API. The server name is fixed to `s18` in the library.

| Kind | Request | Input |
| --- | --- | --- |
| Read | `GET /<procedure>?input=<JSON>` | JSON in the address, without spaces |
| Change | `POST /<procedure>` | JSON body |

Replies are wrapped in `{"result": {"data": ...}}`.

### Read device settings

```
GET /device.userDeviceSettings.getSettings?input={"deviceSerialNo":"<serial>"}
```

Library: `app_settings()`. For the Zappi and Libbi, `config.exportMargin` is the export margin in W:

```json
{ "result": { "data": { "config": { "exportMargin": 100 } } } }
```

The real reply holds more settings.

> [!WARNING]
> The reply may hold PIN codes. Never log or share it.

### Change device settings

```
POST /device.userDeviceSettings.setSettings
```

Library: `set_export_margin()`. The margin is 0 to 10000 W, in steps of 50. Send only the settings to change:

```json
{ "deviceSerialNo": "16042300", "config": { "exportMargin": 100 } }
```

Reply:

```json
{ "result": { "data": { "success": true, "commandId": "..." } } }
```

`exportMargin` is the only setting that was tried.

### Other app procedures

The library does not use these, and this project never tried them. They come from the code of the myenergi app. `serial` stands for `deviceSerialNo`.

| Procedure | Kind | Input | What it does |
| --- | --- | --- | --- |
| `device.command.handleZappiBoost` | Change | `serial`, `mode` (`boost` or `cancel`) | Start or stop "Charge now" on a Zappi 3 |
| `device.command.getStatus` | Read | `serial`, `commandId` | Result of a command |
| `device.getZappiLockFunction` | Read | `serial` | Lock settings |
| `device.command.setZappiLockFunction` | Change | `serial`, `lock` | Change the lock settings |
| `device.info.getLastCharge` | Read | `serial` | Last charging session |
| `device.config.getSuperSchedule` | Read | `serial` | Smart schedule |
| `device.config.setAutoSchedule` | Change | `serial`, `kwh`, `readyByTime`, `timezone`, `initiator` | Charge an amount by a time |

Procedures for sharing, grid services, rewards and the phone app itself are left out.

## Timeouts, retries and errors

Each request has a timeout of 20 seconds, which you can change on `Connection`.

| Situation | Hub API | Account and app API |
| --- | --- | --- |
| 401 | `WrongCredentials` | Renew the token and try once more, then `WrongAppCredentials` |
| Timeout | `TimeoutException` | Reads: up to 3 attempts. Changes: no retry |
| Server error (5xx) | `MyenergiException` | Reads: up to 3 attempts. Changes: no retry |
| Too many requests (429) | `MyenergiException` | Reads: up to 3 attempts, waiting as long as `Retry-After` asks (at most 30 seconds). Changes: no retry |
| No connection | `MyenergiException` | `MyenergiException` |
| Any other status, or a reply in the wrong form | `MyenergiException` | `MyenergiException` |

The library does not repeat hub requests, and does not repeat changes, because the first one may have worked. For the error messages, see [Errors](library.md#errors).

**Polling.** Please poll gently: ha-myenergi reads the devices once per minute. The library reads the export margin, Libbi charge target and charge from grid at most every 5 minutes per device, however often you refresh. Such a read is given up after 30 seconds, so a slow app server does not hold up the device data.
