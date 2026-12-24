# Backend APIs

pymyenergi talks to three myenergi APIs. None is officially documented: this page describes what the library sends and what it reads from the replies. Fields marked with `?` are best guesses.

| API | Server | Login | Used for |
| --- | --- | --- | --- |
| [Hub API](#hub-api) | `director.myenergi.net`, then for example `s18.myenergi.net` | Hub serial and API key | All devices and most controls |
| [Account API](#account-api) | `myaccount.myenergi.com` | App login | Tariff and Libbi settings |
| [App API](#app-api) | `app-api.s18.myenergi.net` | App login | Zappi and Libbi export margin |

## Hub API

**Login:** HTTP Digest, with the hub serial number as username and the API key as password.

**Finding the server:** each hub lives on one server.

1. The library asks `https://director.myenergi.net/cgi-jstatus-E`.
2. The reply header `X_MYENERGI-asn` names the server, for example `s18.myenergi.net`.
3. Later requests go to that server. Every reply repeats the header, so the library follows when a hub moves.
4. After a timeout, a lost connection or a server error, the library asks the director again.

Only names under `myenergi.net` are accepted, because that server receives the login.

**All requests are `GET`**, also those that change something. `<serial>` is the device serial number and the letter before it is the kind: `Z` Zappi, `E` Eddi, `H` Harvi, `L` Libbi.

### Reading

| Endpoint | Returns |
| --- | --- |
| `/cgi-jstatus-*` | All devices, grouped by kind, plus the hub firmware (`fwv`) and server (`asn`) |
| `/cgi-jstatus-<letter><serial>` | One device |
| `/cgi-get-app-key-` | Names of the site (`siteName`) and devices |
| `/cgi-boost-time-Z<serial>` | Zappi boost timers |
| `/cgi-jdayhour-<letter><serial>-<year>-<month>-<day>-<hour>-<hours>` | Energy per hour |
| `/cgi-jday-<letter><serial>-<year>-<month>-<day>-<hour>-0-<minutes>` | Energy per minute |

`/cgi-jstatus-*` answers like this (shortened):

```json
[
  { "eddi": [{ "sno": 10088800, "sta": 1, "grd": 4429 }] },
  { "zappi": [{ "sno": 16042300, "sta": 1, "zmo": 1, "pst": "B2" }] },
  { "asn": "s18.myenergi.net", "fwv": "3401S3077" }
]
```

### Controlling

A refused command is also HTTP 200, with a `status` other than 0 (for example `-12` for an unknown serial). The library raises an error for this on every hub command (account API writes use a true or false `status` and are not checked). Only the Zappi mode reply has been recorded; other commands are assumed to answer the same way.

| Endpoint | What it does |
| --- | --- |
| `/cgi-zappi-mode-Z<serial>-<mode>-0-0-0000` | Set the mode: 1 Fast, 2 Eco, 3 Eco+, 4 Stopped |
| `/cgi-zappi-mode-Z<serial>-0-10-<kWh>-0000` | Start a boost |
| `/cgi-zappi-mode-Z<serial>-0-11-<kWh>-<HHMM>` | Start a smart boost, ready by a time |
| `/cgi-zappi-mode-Z<serial>-0-2-0-0000` | Stop the boost |
| `/cgi-set-min-green-Z<serial>-<percent>` | Set the minimum green level |
| `/cgi-zappi-phase-setting-Z<serial>-<setting>` | Set the phases: 0 one, 1 three, 2 automatic |
| `/cgi-jlock-<serial>-00000010` | Unlock the Zappi for this session |
| `/cgi-cancel-smartregs-charge-delay-Z<serial>` | Cancel the smart charging regulations delay |
| `/cgi-eddi-mode-E<serial>-<mode>` | Set the mode: 0 Stopped, 1 Normal |
| `/cgi-eddi-boost-E<serial>-10-<target>-<minutes>` | Start a boost: target 1 or 2 is a heater, 11 or 12 a relay |
| `/cgi-eddi-boost-E<serial>-1-<target>-0` | Cancel the boost |
| `/cgi-set-heater-priority-E<serial>` | Read the heater priority and its `cpm` value |
| `/cgi-set-heater-priority-E<serial>-<target>-<cpm>` | Set the heater priority |
| `/cgi-libbi-mode-L<serial>-<mode>` | Set the mode: 0 Stopped, 1 Normal, 5 Export |
| `/cgi-set-priority-<letter><serial>-<priority>` | Set the device priority |

### Device fields

A field can be missing from any reply. The `data` property of a device holds the full reply.

| Field | Devices | Meaning |
| --- | --- | --- |
| `sno`, `fwv` | All | Serial number, firmware version |
| `dat`, `tim` | All | Date and time of the device's last report, probably in UTC |
| `ectt1` to `ectt6` | All | Name of each CT clamp, such as `Grid`, `Generation`, `Internal Load`, or `None` |
| `ectp1` to `ectp6` | All | Power of each CT clamp in W |
| `ect1p` to `ect6p` | All | Phase of each CT clamp |
| `grd`, `gen` | Zappi, Eddi, Libbi | Grid and generated power in W |
| `vol`, `frq` | Zappi, Eddi, Libbi | Voltage in 0.1 V, frequency in Hz |
| `pri`, `pha` | Zappi, Eddi, Libbi | Priority, phase that L1 is connected to |
| `sta` | Zappi, Eddi, Libbi | Status code, see below |
| `che` | Zappi, Eddi, Libbi | Energy this session in kWh |
| `zmo` | Zappi | Charge mode, same numbers as the mode command |
| `pst` | Zappi | Plug status, see below |
| `lck` | Zappi | Lock settings, see below |
| `mgl` | Zappi | Minimum green level in % |
| `tbk`, `sbk`, `sbh`, `sbm` | Zappi | Boost kWh, smart boost kWh, hour and minute |
| `phaseSetting` | Zappi | `SINGLE_PHASE`, `THREE_PHASE` or `AUTO` |
| `zsh` | Zappi | 54, 55 and 56 are smart charging delays |
| `pwm` | Zappi | Charge signal in 0.01 % |
| `dst`, `tz` | Zappi, Libbi | Daylight saving time, time zone |
| `beingTamperedWith` | Zappi | The front cover is removed |
| `newBootloaderAvailable` | Zappi, Libbi | A firmware update is available |
| `bsm` | Zappi, Eddi | 1 during a manual boost (Zappi: ?) |
| `rbt` | Eddi | Remaining boost time |
| `hno`, `hpri` | Eddi | Active heater, heater priority |
| `ht1`, `ht2`, `tp1`, `tp2` | Eddi | Probe names and temperatures in °C. 127 means no probe |
| `hsk` | Eddi | Heatsink temperature in 0.1 °C |
| `r1a`, `r2a` | Eddi | Relay 1 and 2 active ? |
| `soc` | Libbi | State of charge in % |
| `mbc`, `mic` | Libbi | Battery size in Wh, inverter size in W |
| `lmo` | Libbi | Mode: `STOP`, `BALANCE` (Normal) or `DRAIN` (Export) |

Status (`sta`):

| Code | Zappi | Eddi | Libbi |
| --- | --- | --- | --- |
| 0 | ? | ? | Off |
| 1 | Paused | Paused | On |
| 2 | ? | ? | Battery Full |
| 3 | Charging | Diverting | |
| 4 | Boosting | Boosting | Idle |
| 5 | Completed | Max temp reached | Charging |
| 6 | | Stopped | Discharging |

The Libbi has many more codes, mostly faults: see `STATES` in [libbi.py](../pymyenergi/libbi.py).

Plug status (`pst`): `A` disconnected, `B1` connected, `B2` waiting for EV, `C1` ready to charge, `C2` charging, `F` fault.

Lock settings (`lck`) are bits: 1 locked, 2 lock when plugged in, 4 lock when unplugged, 8 charge when locked, 16 charge session allowed.

### Energy history

The reply is `{"U<serial>": [rows]}`, with one row per hour or minute and times in UTC. Energy is in joules: divide by 3,600,000 for kWh. A field that is 0 is left out.

| Field | Meaning |
| --- | --- |
| `yr`, `mon`, `dom`, `dow`, `hr`, `min` | Date and time |
| `imp`, `exp` | Grid import and export |
| `gep` | Generated |
| `h1d`, `h2d`, `h3d` | Green energy used by the device. The three are added up |
| `h1b`, `h2b`, `h3b` | Boosted energy used by the device |
| `pect1` to `pect6`, `nect1` to `nect6` | Positive and negative energy of each CT clamp |
| `bcp1`, `bdp1` | Battery charge and discharge |
| `ivi1`, `ive1` | Inverter import and export |
| `pvp1` | Solar energy, only used from minute data |

## Account API

**Login:** the email and password of the myenergi app. The library logs in to myenergi's AWS Cognito user pool (region `eu-west-2`) with [pycognito](https://pypi.org/project/pycognito/) and sends the access token as `Authorization: Bearer <token>`.

**Guest accounts:** if you were invited to someone else's location, the library adds `invitationId=<id>` to each request. For your own location leave the parameter out: an empty `invitationId` is refused with HTTP 400 on `Hubs/EnergyProvider` and `GetDualTariffEnergyPrices`.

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

## App API

The newer backend of the myenergi app, a [tRPC](https://trpc.io) API. It uses the same token as the account API. Replies are wrapped in `{"result": {"data": ...}}`.

The library reads app settings (export margin, Libbi charge target and charge from grid) at most every 5 minutes per device, however often it polls.

| Request | Used for |
| --- | --- |
| `GET /device.userDeviceSettings.getSettings?input={"deviceSerialNo":"<serial>"}` | Read a device's settings (`app_settings()`); for the Zappi and Libbi they include `config.exportMargin` |
| `POST /device.userDeviceSettings.setSettings` | Set the export margin in W |

The body of the second request, and its reply:

```json
{ "deviceSerialNo": "16042300", "config": { "exportMargin": 100 } }
```

```json
{ "result": { "data": { "success": true, "commandId": "..." } } }
```

The server name is fixed to `s18` in the library.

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
