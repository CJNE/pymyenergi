# Backend APIs

pymyenergi talks to three myenergi APIs. This page lists their endpoints. The fields and status codes in the replies are in [Reply fields and codes](api-fields.md).

| API | Base URL | Login | Used for |
| --- | --- | --- | --- |
| [Hub API](#hub-api) | `https://s18.myenergi.net` (differs per hub) | Hub serial and API key | All devices and most controls |
| [Account API](#account-api) | `https://myaccount.myenergi.com` | App login | Tariff and Libbi settings |
| [App API](#app-api) | `https://app-api.s18.myenergi.net` | App login | Export margin |

> [!NOTE]
> myenergi does not document these APIs and can change them without warning. What this page says comes from real replies, the myenergi app and website, and [community notes](https://github.com/twonk/MyEnergi-App-Api). Endpoints under "Not used by the library" were never tried by this project.

**On this page**

- [Hub API](#hub-api): [authentication](#hub-authentication), [read endpoints](#read-endpoints), [commands](#commands)
- [Account API](#account-api): [authentication](#account-authentication), [endpoints](#account-endpoints)
- [App API](#app-api)
- [Timeouts, retries and errors](#timeouts-retries-and-errors)

**Placeholders**

| Placeholder | Meaning |
| --- | --- |
| `<serial>` | Serial number of the device |
| `<id>` | Kind letter and serial number, such as `Z16042300`. `Z` is Zappi, `E` Eddi, `H` Harvi, `L` Libbi |

## Hub API

### Hub authentication

HTTP Digest, with the hub serial number as username and the API key as password.

Each hub lives on one server, which the library finds like this:

1. It asks `https://director.myenergi.net/cgi-jstatus-E`.
2. The reply header `X_MYENERGI-asn` names the server, for example `s18.myenergi.net`.
3. Later requests go to that server. Every reply repeats the header, so the library follows when a hub moves.
4. After a timeout, a lost connection or a server error, it asks the director again.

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

The date and hour are the start, in UTC. The last number is how many hours or minutes to return. A Harvi has no history.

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

Without values, this command only reads. `hpri` is the heater that goes first and `cpm` the check period in minutes.

```json
{ "hpri": 1, "cpm": 15 }
```

### Commands

Commands are also `GET` requests. The hub answers before the device acts:

```json
{ "status": 0, "statustext": "", "asn": "s18.myenergi.net" }
```

A refused command is HTTP 200 too, with a `status` other than 0, for example `-12` for an unknown serial number. The library then raises an error. Only the reply to the Zappi mode command has been recorded; the other commands are assumed to answer the same way.

Whether the device carried it out shows later in the status field [`cmt`](api-fields.md#command-result-cmt). The library does not check that field.

#### Zappi

| Endpoint | What it does | Library |
| --- | --- | --- |
| `/cgi-zappi-mode-Z<serial>-<mode>-0-0-0000` | Set the [charge mode](api-fields.md#charge-mode-zmo) | `set_charge_mode()`, `stop_charge()` |
| `/cgi-zappi-mode-Z<serial>-0-10-<kWh>-0000` | Start a boost | `start_boost()` |
| `/cgi-zappi-mode-Z<serial>-0-11-<kWh>-<HHMM>` | Start a smart boost, ready by a time | `start_smart_boost()` |
| `/cgi-zappi-mode-Z<serial>-0-2-0-0000` | Stop the boost | `stop_boost()` |
| `/cgi-set-min-green-Z<serial>-<percent>` | Set the minimum green level | `set_minimum_green_level()` |
| `/cgi-zappi-phase-setting-Z<serial>-<setting>` | Set the phases: 0 one, 1 three, 2 automatic | `set_phase_setting()` |
| `/cgi-jlock-<serial>-00000010` | Unlock for this session | `unlock()` |
| `/cgi-cancel-smartregs-charge-delay-Z<serial>` | Cancel the smart charging regulations delay | `cancel_smartregs_charge_delay()` |
| `/cgi-set-priority-Z<serial>-<priority>` | Set the device priority | `set_priority()` |

A Zappi 3 is [reported](https://github.com/CJNE/ha-myenergi/issues/944) to accept the mode command and ignore it.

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

#### Not used by the library

| Endpoint | What it does |
| --- | --- |
| `/cgi-jhour-<id>-<year>-<month>-<day>-<hour>` | Read the energy of one hour |
| `/cgi-boost-time-<id>-<slot>-<start>-<duration>-<days>` | Set a boost timer. Start and duration are in minutes, days as in `bdd` |
| `/cgi-jlock-<serial>-01000000` | Allow charging on a locked Zappi |
| `/cgi-batt-discharge-<id>-<state>` | Let a Zappi or Eddi use Libbi battery power. The values of `<state>` are not confirmed |
| `/cgi-set-app-key-<key>=<value>` | Store a name |

The app also has commands to register a hub and install firmware. They are left out on purpose, because they can break an installation.

## Account API

### Account authentication

The login is the email and password of the myenergi app. The library logs in to myenergi's AWS Cognito user pool (region `eu-west-2`) with [pycognito](https://pypi.org/project/pycognito/) and sends the access token as `Authorization: Bearer <token>`.

**Guest accounts.** If you were invited to someone else's location, the library adds `invitationId=<id>` to each request. For your own location leave the parameter out: an empty `invitationId` is refused with HTTP 400 on `Hubs/EnergyProvider` and `GetDualTariffEnergyPrices`.

### Account endpoints

Replies are wrapped in `{"content": ...}`.

| Request | Used for | Checked |
| --- | --- | --- |
| `GET /api/Location` | Locations with address and `energySetup`; find a guest invitation | Yes |
| `GET /api/Product/UserHubsAndDevices` | Find the hub id; `hubs_and_devices()` returns the hubs with their devices | Yes |
| `GET /api/AccountAccess/Hubs` | Hubs, their shares and devices | Yes |
| `GET /api/AccountAccess/Hubs/EnergyProvider?hubId=<id>` | Energy provider and tariff name | Yes |
| `GET /api/EnergySetup/GetDualTariffEnergyPrices?hubId=<id>` | Tariff prices; empty when none are stored, as for a dynamic tariff | Yes |
| `GET /api/EnergySetup/GetEnergyProviders?countryCode=<code>` | Every supplier and tariff on offer | Yes |
| `PUT /api/Location` | Save address, supplier and tariff | Yes, only with unchanged values |
| `POST /api/EnergySetup/SaveDualTariffEnergyPrices` | Replace all tariff prices | No |
| `GET /api/EnergySetup/GetBestPriceIntervalsGraph?hubId=<id>&dateOfTariff=<YYYY-MM-DD>` | Half-hourly prices of a day, also for a dynamic tariff | Yes |
| `POST /api/Graphs/DevicesOfHubData` | Energy rows for the website's graphs; reads only, although it is a `POST` (not used by the library) | Yes |
| `GET /api/AccountAccess/LibbiComponents?serialNo=<serial>` | The parts of a Libbi; `libbi_components()` | No |
| `GET /api/AccountAccess/LibbiMode?serialNo=<serial>` | Read charge from grid | No |
| `PUT /api/AccountAccess/LibbiMode?chargeFromGrid=<true or false>&serialNo=<serial>` | Set charge from grid | No |
| `GET /api/AccountAccess/<serial>/LibbiChargeSetup` | Read the charge target (`energyTarget`, in Wh) | No |
| `PUT /api/AccountAccess/<serial>/TargetEnergy?targetEnergy=<Wh>` | Set the charge target | No |

"Checked" means tried with an owner account in the Netherlands in December 2026. Guest accounts were not checked. The fields of the save requests below are taken from the website's code. Saving supplier and tariff was tried once without changing anything, and nothing on the account changed. Changing to another tariff and saving prices were not tried.

> [!WARNING]
> The reply of `/api/AccountAccess/Hubs` contains the hub password. Never log or share it.

In `EnergyProvider` and `GetEnergyProviders`, flags such as `isEconomy`, `isFlexible` and `isEntsoe` are the strings `"True"` and `"False"`. In `energySetup` of `/api/Location` they are booleans.

### Prices and graphs

`GetBestPriceIntervalsGraph` answers with `energyPrices`, 48 entries of `valueWithoutVAT`, `valueWithVAT`, `validFrom` and `validTo`, plus `fromInterval1`, `toInterval1` and `currency`. It is empty for a day whose prices are not out yet.

`DevicesOfHubData` takes `{"hubId": ..., "dayTimestampsUtc": [<milliseconds of local midnight>]}` and answers with `content`, holding the rows per minute for each device serial number.

### Saving supplier and tariff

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

On success `status` is true and `content` holds the schedules.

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

The library reads app settings (export margin, Libbi charge target and charge from grid) at most every 5 minutes per device, however often it polls.

### Read device settings

```
GET /device.userDeviceSettings.getSettings?input={"deviceSerialNo":"<serial>"}
```

Library: `app_settings()`. For the Zappi and Libbi, `config.exportMargin` is the export margin in W.

> [!WARNING]
> The reply may hold PIN codes. Never log or share it.

### Change device settings

```
POST /device.userDeviceSettings.setSettings
```

Library: `set_export_margin()`. Send only the settings to change:

```json
{ "deviceSerialNo": "16042300", "config": { "exportMargin": 100 } }
```

```json
{ "result": { "data": { "success": true, "commandId": "..." } } }
```

`exportMargin` is the only setting that was tried.

### Not used by the library

These come from the code of the myenergi app. `serial` stands for `deviceSerialNo`.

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

Changes are not repeated after a timeout, because the first one may have worked. Please poll gently: ha-myenergi uses once per minute.
