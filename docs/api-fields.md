# Reply fields and codes

What the fields and codes in the replies of the [hub API](api.md#hub-api) mean.

- A field can be missing from any reply. Some are left out when their value is 0.
- `?` marks a best guess.
- Not every field has a property in the library. The `data` property of a device holds the full reply.

**On this page**

- [Device status fields](#device-status-fields): [all devices](#all-devices), [Zappi](#zappi), [Eddi](#eddi), [Libbi](#libbi)
- [Energy history fields](#energy-history-fields)
- [Boost timer fields](#boost-timer-fields)
- [Codes](#codes): [status](#status-sta), [detailed Zappi status](#detailed-zappi-status-zsh), [Libbi status](#libbi-status-sta), [charge mode](#charge-mode-zmo), [plug](#plug-status-pst), [lock](#lock-settings-lck), [command result](#command-result-cmt), [product](#product-codes-productcode)

## Device status fields

Returned by [`/cgi-jstatus-...`](api.md#device-status).

### All devices

A Harvi sends only the fields of the first table.

| Field | Unit | Meaning |
| --- | --- | --- |
| `sno` | | Serial number |
| `fwv` | | Firmware version |
| `productCode`, `deviceClass` | | [Product code](#product-codes-productcode) and kind, such as `ZAPPI` |
| `dat`, `tim` | | Date (`DD-MM-YYYY`) and time of the last report, probably in UTC |
| `ectt1` to `ectt6` | | Name of each CT clamp, such as `Grid`, `Generation`, `Internal Load`, or `None` |
| `ectp1` to `ectp6` | W | Power of each CT clamp |
| `ect1p` to `ect6p` | | Phase of each CT clamp |

The Zappi, Eddi and Libbi also send:

| Field | Unit | Meaning |
| --- | --- | --- |
| `sta` | | [Status](#status-sta) |
| `cmt` | | [Result of the last command](#command-result-cmt) |
| `div` | W | Power the device uses. Negative when a Libbi discharges. The app shows less than 100 W as 0 |
| `che` | kWh | Energy this session |
| `grd` | W | Grid power. Positive is import, negative is export |
| `gen` | W | Generated power |
| `vol` | 0.1 V | Voltage |
| `frq` | Hz | Frequency |
| `pri` | | Device priority |
| `pha` | | Phase that L1 is connected to ? |
| `dst`, `tz` | | Daylight saving time, time zone |
| `isVHubEnabled` | | The device has a built-in hub (vHub) that is in use |
| `g100LockoutState` | | Lockout by the UK export limit (G100): `NONE`, `LOCAL` or `MANUFACTURER` |
| `newAppAvailable`, `newBootloaderAvailable` | | A firmware or bootloader update is available |

### Zappi

| Field | Unit | Meaning |
| --- | --- | --- |
| `zmo` | | [Charge mode](#charge-mode-zmo) |
| `zsh` | | [Detailed status](#detailed-zappi-status-zsh) |
| `pst` | | [Plug status](#plug-status-pst) |
| `lck` | | [Lock settings](#lock-settings-lck) |
| `mgl` | % | Minimum green level |
| `phaseSetting` | | `SINGLE_PHASE`, `THREE_PHASE` or `AUTO` |
| `pwm` | 0.01 % | Charge signal to the vehicle |
| `bsm`, `bss`, `bst` | | 1 while a manual, smart or timed boost is active |
| `tbk` | kWh | Boost amount. The app names it the amount that remains, community notes subtract `che` from it ? |
| `sbk` | kWh | Smart boost amount. Stays stored after the boost ends |
| `sbh`, `sbm` | | Hour and minute the smart boost must be ready. Stays stored after the boost ends |
| `batteryDischargeEnabled` | | The Zappi may use Libbi battery power |
| `beingTamperedWith` | | The front cover is removed |
| `wifiLink`, `ethernetLink` | | Connected by Wi-Fi or cable |
| `ocppEnabled` | | Control by another party over OCPP is on |
| `zs`, `zsl`, `rac`, `rrac`, `rdc` | | Unknown. The app does not read them |

### Eddi

| Field | Unit | Meaning |
| --- | --- | --- |
| `hno` | | Active heater |
| `hpri` | | Heater that goes first |
| `ht1`, `ht2` | | Names of the heaters |
| `tp1`, `tp2` | °C | Probe temperatures. 127 or -1 means no probe. The app falls back to `pt1` and `pt2` |
| `rbc` | | A relay board is connected ? The app shows temperatures only when this is set |
| `r1a`, `r2a` | | Relay 1 and 2 active ? |
| `r1b`, `r2b` | | Unknown. The app does not read them |
| `bsm`, `bst` | | 1 while a manual or timed boost is active |
| `rbt` | s | Remaining boost time |
| `hsk` | 0.1 °C | Heatsink temperature |
| `tc1`, `tc2` | °C | Temperatures of a Warmstone heater. The app shows the highest ? |
| `batteryDischargeEnabled` | | The Eddi may use Libbi battery power |

### Libbi

| Field | Unit | Meaning |
| --- | --- | --- |
| `soc` | % | State of charge |
| `mbc` | Wh | Battery size |
| `mic` | W | Inverter size |
| `lmo` | | Mode: `STOP`, `BALANCE` (Normal) or `DRAIN` (Export). The app also knows `CAPTURE`, `CHARGE` and `MATCH` |
| `pvDirectlyConnected` | | Solar panels are connected to the Libbi itself |
| `batteryDischargingBoost` | | The battery supplies a boost ? |
| `countryCode` | | Country, such as `GBR` |
| `isp` | | Unknown. The app does not read it |

## Energy history fields

Returned by [`/cgi-jdayhour-...` and `/cgi-jday-...`](api.md#energy-history), with one row per hour or minute.

Times are in UTC. Energy is in joules: divide by 3,600,000 for kWh. A field that is 0 is left out, also `hr` and `min`.

| Field | Meaning |
| --- | --- |
| `yr`, `mon`, `dom`, `dow`, `hr`, `min` | Date and time |
| `imp`, `exp` | Grid import and export |
| `gep` | Generated |
| `gen` | Used by the generator itself, for example an inverter at night ? |
| `h1d`, `h2d`, `h3d` | Green energy used by the device. The three are added up. Includes grid energy when a Zappi charges in Fast mode |
| `h1b`, `h2b`, `h3b` | Boosted energy used by the device |
| `pect1` to `pect6`, `nect1` to `nect6` | Positive and negative energy of each CT clamp |
| `bcp1`, `bdp1` | Battery charge and discharge |
| `ivi1`, `ive1` | Inverter import and export |
| `pvp1` | Solar energy, only used from minute data |
| `v1` | Voltage in 0.1 V |
| `frq` | Frequency in 0.01 Hz |

## Boost timer fields

Returned by [`/cgi-boost-time-...`](api.md#boost-timers).

| Field | Meaning |
| --- | --- |
| `slt` | Slot. On an Eddi the first digit is the output: 1 heater 1, 2 heater 2, 5 relay 1, 6 relay 2 |
| `bsh`, `bsm` | Start hour and minute |
| `bdh`, `bdm` | Duration in hours and minutes. 0 means the timer is not in use |
| `bdd` | Days, such as `01111100` for Monday to Friday. The first digit is not used, then Monday to Sunday |

## Codes

### Status (`sta`)

| Code | Zappi | Eddi |
| --- | --- | --- |
| 1 | Paused | Paused |
| 3 | Charging | Diverting |
| 4 | Boosting. Also sent in Fast mode without a boost | Boosting |
| 5 | Completed | Max temp reached |
| 6 | | Stopped |

For a Libbi, see [Libbi status](#libbi-status-sta). For a Zappi, `zsh` says more.

### Detailed Zappi status (`zsh`)

The app builds its Zappi status from this code, on firmware 3.112 and newer. The library uses it for `app_status`.

| Code | Meaning |
| --- | --- |
| 1, 2 | Vehicle not connected |
| 4 | Waiting for surplus |
| 5 | Surplus available |
| 6 | Locked, if `lck` says so and the session is not allowed. Otherwise the app uses `sta` |
| 7 | Waiting for temperature |
| 8 | Waiting for the vehicle |
| 9 | The vehicle prevents charging |
| 10 | The vehicle is full |
| 11 | Checking the RCD |
| 12 | Charging |
| 13 | Importing |
| 14 | Stopping |
| 17 | Waiting for a limit |
| 18 | The vehicle asks for ventilation |
| 19 | Restarting |
| 50 | Charging blocked |
| 51 | Preconditioning the vehicle |
| 52 | Switching phases |
| 53 | Charging stopped |
| 54 | Smart charging regulations: random delay before the start |
| 55 | Smart charging regulations: random delay before the finish |
| 56 | Smart charging regulations: smart charge delay |
| 59 | Not operative |
| 60 | Waiting for the schedule |
| 61 | Session stopped |

Faults:

| Code | Meaning |
| --- | --- |
| 21 | Wrong cable |
| 22 | Bad pilot signal |
| 23 | Lock fault |
| 24 | Output fault |
| 25 | Protective earth (PE) fault |
| 26 | Communications error |
| 27 | Self test failed |
| 28 | Contactor fault |
| 29 | RCD tripped |
| 30 | Overload |
| 31 | Voltage out of range |
| 32 | Voltage mismatch |
| 33 | Wrong phase rotation |
| 34 | Wrong hardware |
| 57 | Connection to the master device lost |
| 58 | Grid CT clamp lost |

### Libbi status (`sta`)

The app and the library do not agree on every code. No Libbi was available to check which is right.

| Code | Library | App |
| --- | --- | --- |
| 0 | Off | |
| 1 | On | |
| 2 | Battery Full | |
| 4 | Idle | |
| 5 | Charging | Charging |
| 6 | Discharging | Discharging |
| 7 | Duration Charging | Scheduled charge, by duration |
| 8 | Duration Drain | Scheduled discharge, by duration |
| 9 | | Scheduled charge, by energy |
| 10 | | Scheduled discharge, by energy |
| 11 | Stopped | Stopped |
| 12 | Target Charge | Scheduled charge, by state of charge |
| 13 | | Scheduled discharge, by state of charge |
| 51 | Boosting | Charging at the grid limit |
| 52 | | Discharging at the grid limit |
| 53 | Boosting | Charging at the device limit |
| 54 | | Discharging at the device limit |
| 55 | Boosting | Charging at the group limit |
| 56 | | Discharging at the group limit |
| 57 | | Connection to the Harvi lost |
| 102 | Battery Full | Full |
| 104 | Full | Full |
| 106 | Grid CT Lost | Grid CT clamp lost |
| 107 | Local Comms Lost | Connection to the master device lost |
| 108 | | Export limited |
| 156 | Battery Lost | Battery lost |
| 183 | Inv Comms Lost | Connection to the inverter lost |
| 233 | SoC Recovery | State of charge recovery |
| 234 | Calibration Charge | Calibration charge |
| 251 | Upgrading DSP | Upgrading DSP |
| 252 | Upgrading ARM | Upgrading ARM |
| 253 | BMS Upgrading | Upgrading BMS |
| 255 | | Unknown inverter status |

The library knows more fault codes, from the user manual: see `STATES` in [libbi.py](../pymyenergi/libbi.py).

### Charge mode (`zmo`)

| Code | Mode |
| --- | --- |
| 1 | Fast |
| 2 | Eco |
| 3 | Eco+ |
| 4 | Stopped |

### Plug status (`pst`)

| Code | Meaning |
| --- | --- |
| `A` | Vehicle not connected |
| `B1` | Vehicle connected |
| `B2` | Waiting for the vehicle |
| `C1` | Vehicle ready to charge |
| `C2` | Charging |
| `F` | Fault |

### Lock settings (`lck`)

A sum of these values:

| Value | Meaning |
| --- | --- |
| 1 | Locked now |
| 2 | Lock when plugged in |
| 4 | Lock when unplugged |
| 8 | Charge when locked |
| 16 | Charge session allowed |

Example: 24 is 8 + 16.

### Command result (`cmt`)

| Code | Meaning |
| --- | --- |
| 1 to 10 | The last command is being carried out |
| 253 | The last command failed |
| 254 | The last command succeeded |
| 255 | No command received yet |

### Product codes (`productCode`)

Also the first part of `fwv`, before the `S`: `3560S5.418` is a Zappi 2.

| Code | Product |
| --- | --- |
| `3170` | Harvi |
| `3200`, `3202` | Eddi |
| `3300` | Zappi 1 |
| `3560`, `3562` | Zappi 2 |
| `3401`, `3402` | Hub |
| `3702` | Libbi |
| `5500` | Zappi 3 |
