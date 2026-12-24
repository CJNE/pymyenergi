# Reply fields and codes

What the fields and codes in the replies of the [hub API](api.md#hub-api) mean.

- A field can be missing from any reply. Some are left out when their value is 0.
- `?` marks a best guess.
- The Library column names the property that holds the value. The `data` property of a device holds the full reply, including fields without a property.

**On this page**

- [Device status fields](#device-status-fields): [all devices](#all-devices), [Zappi](#zappi), [Eddi](#eddi), [Libbi](#libbi)
- [Energy history fields](#energy-history-fields)
- [Boost timer fields](#boost-timer-fields)
- [Codes](#codes): [status](#status-sta), [detailed Zappi status](#detailed-zappi-status-zsh), [Libbi status](#libbi-status-sta), [charge mode](#charge-mode-zmo), [plug](#plug-status-pst), [lock](#lock-settings-lck), [command result](#command-result-cmt), [product](#product-codes-productcode)

## Device status fields

Returned by [`/cgi-jstatus-...`](api.md#device-status).

### All devices

A Harvi sends only these:

| Field | Unit | Meaning | Library |
| --- | --- | --- | --- |
| `sno` | | Serial number | `serial_number` |
| `fwv` | | Firmware version | `firmware_version` |
| `productCode` | | [Product code](#product-codes-productcode) | |
| `deviceClass` | | Kind, such as `ZAPPI` | |
| `dat`, `tim` | | Date (`DD-MM-YYYY`) and time of the last report, probably in UTC | `date`, `time` |
| `ectt1` to `ectt6` | | Name of each CT clamp, such as `Grid`, `Generation`, `Internal Load`, or `None` | `ct1.name` |
| `ectp1` to `ectp6` | W | Power of each CT clamp | `ct1.power` |
| `ect1p` to `ect6p` | | Phase of each CT clamp | `ct1.phase` |

The Zappi, Eddi and Libbi also send:

| Field | Unit | Meaning | Library |
| --- | --- | --- | --- |
| `sta` | | [Status](#status-sta) | `status` |
| `cmt` | | [Result of the last command](#command-result-cmt) | |
| `div` | W | Power the device uses. Negative when a Libbi discharges. The app shows less than 100 W as 0 | |
| `che` | kWh | Energy this session | `charge_added` (Zappi), `consumed_session` |
| `grd` | W | Grid power. Positive is import, negative is export | `power_grid` |
| `gen` | W | Generated power | `power_generated` |
| `vol` | 0.1 V | Voltage | `supply_voltage`, in V |
| `frq` | Hz | Frequency | `supply_frequency` |
| `pri` | | Device priority | `priority` |
| `pha` | | Phase that L1 is connected to ? | `l1_phase` (Zappi, Eddi) |
| `dst`, `tz` | | Daylight saving time, time zone | `is_dst`, `tz` (Zappi) |
| `isVHubEnabled` | | The device has a built-in hub (vHub) that is in use | `is_vhub_enabled` |
| `g100LockoutState` | | Lockout by the UK export limit (G100): `NONE`, `LOCAL` or `MANUFACTURER` | |
| `newAppAvailable` | | A firmware update is available | |
| `newBootloaderAvailable` | | A bootloader update is available | `update_available` (Zappi) |

### Zappi

| Field | Unit | Meaning | Library |
| --- | --- | --- | --- |
| `zmo` | | [Charge mode](#charge-mode-zmo) | `charge_mode` |
| `zsh` | | [Detailed status](#detailed-zappi-status-zsh) | `app_status`, `fault` |
| `pst` | | [Plug status](#plug-status-pst) | `plug_status`, `plugged_in`, `is_charging` |
| `lck` | | [Lock settings](#lock-settings-lck) | See [Lock settings](#lock-settings-lck) |
| `mgl` | % | Minimum green level | `minimum_green_level` |
| `phaseSetting` | | `SINGLE_PHASE`, `THREE_PHASE` or `AUTO` | `num_phases`: `1`, `3` or `auto` |
| `pwm` | 0.01 % | Charge signal to the vehicle | `pwm`, in % |
| `bsm`, `bss`, `bst` | | 1 while a manual, smart or timed boost is active | `active_boost` |
| `tbk` | kWh | Boost amount. It may be the amount that remains, or the amount that was set ? | `boost_amount` |
| `sbk` | kWh | Smart boost amount. Stays stored after the boost ends | `smart_boost_amount` |
| `sbh`, `sbm` | | Hour and minute the smart boost must be ready. Stays stored after the boost ends | `smart_boost_start_hour`, `smart_boost_start_minute` |
| `batteryDischargeEnabled` | | The Zappi may use Libbi battery power | |
| `beingTamperedWith` | | The front cover is removed | `being_tampered_with` |
| `wifiLink`, `ethernetLink` | | Connected by Wi-Fi or cable | |
| `ocppEnabled` | | Control by another party over OCPP is on | |
| `zs`, `zsl`, `rac`, `rrac`, `rdc` | | Unknown. The app does not read them | Same names |

### Eddi

| Field | Unit | Meaning | Library |
| --- | --- | --- | --- |
| `hno` | | Active heater | `active_heater` |
| `hpri` | | Heater that goes first | `heater_priority` |
| `ht1`, `ht2` | | Names of the heaters | `temp_name_1`, `temp_name_2` |
| `tp1`, `tp2` | °C | Probe temperatures. 127 means no probe | `temp_1`, `temp_2`. -1 means no probe |
| `pt1`, `pt2` | °C | Probe temperatures the app uses when `tp1` and `tp2` are missing ? | |
| `rbc` | | A relay board is connected ? The app shows temperatures only when this is set | |
| `r1a`, `r2a` | | Relay 1 and 2 active ? | `r1a`, `r2a` |
| `r1b`, `r2b` | | Unknown. The app does not read them | `r1b` |
| `bsm` | | 1 while a manual boost is active | `is_boosting` |
| `bst` | | 1 while a timed boost is active | |
| `rbt` | s | Remaining boost time | `remaining_boost_time` |
| `hsk` | 0.1 °C | Heatsink temperature | `hsk`, in °C |
| `tc1`, `tc2` | °C | Temperatures of a Warmstone heater. The app shows the highest ? | |
| `batteryDischargeEnabled` | | The Eddi may use Libbi battery power | |

### Libbi

| Field | Unit | Meaning | Library |
| --- | --- | --- | --- |
| `soc` | % | State of charge | `state_of_charge` |
| `mbc` | Wh | Battery size | `battery_size`, in kWh |
| `mic` | W | Inverter size | `inverter_size`, in kW |
| `lmo` | | Mode: `STOP`, `BALANCE` (Normal) or `DRAIN` (Export). The app also knows `CAPTURE`, `CHARGE` and `MATCH` | `local_mode` |
| `pvDirectlyConnected` | | Solar panels are connected to the Libbi itself | |
| `batteryDischargingBoost` | | The battery supplies a boost ? | |
| `countryCode` | | Country, such as `GBR` | |
| `isp` | | Unknown. The app does not read it | |

## Energy history fields

Returned by [`/cgi-jdayhour-...` and `/cgi-jday-...`](api.md#energy-history), with one row per hour or minute.

Times are in UTC. Energy is in joules: divide by 3,600,000 for kWh. A field that is 0 is left out, also `hr` and `min`.

The Library column names the key in `history_data`, in kWh.

| Field | Meaning | Library |
| --- | --- | --- |
| `yr`, `mon`, `dom`, `dow`, `hr`, `min` | Date and time | |
| `imp`, `exp` | Grid import and export | `grid_import`, `grid_export` |
| `gep` | Generated | `generated` |
| `gen` | Used by the generator itself, for example an inverter at night ? | |
| `h1d`, `h2d`, `h3d` | Green energy used by the device. Includes grid energy when a Zappi charges in Fast mode | `device_green`, added up |
| `h1b`, `h2b`, `h3b` | Boosted energy used by the device | `device_boosted`, added up |
| `pect1` to `pect6`, `nect1` to `nect6` | Positive and negative energy of each CT clamp | `ct_<name>`, positive minus negative |
| `bcp1`, `bdp1` | Battery charge and discharge | `battery_charge`, `battery_discharge` |
| `ivi1`, `ive1` | Inverter import and export | `inverter_import`, `inverter_export` |
| `pvp1` | Solar energy | `pv_total`, only from minute data |
| `v1` | Voltage in 0.1 V | |
| `frq` | Frequency in 0.01 Hz | |

`device_total` is `device_green` plus `device_boosted`.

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
| 51 | Preconditioning the vehicle |
| 52 | Switching phases |
| 53 | Charging stopped |
| 54 | Smart charging regulations: random delay before the start |
| 55 | Smart charging regulations: random delay before the finish |
| 56 | Smart charging regulations: smart charge delay |
| 59 | Not operative |
| 60 | Waiting for the schedule |
| 61 | Session stopped |

Codes 0 and 3 have no text in the app.

These codes are faults. The library also returns them in `fault`:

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
| 50 | Charging blocked |
| 57 | Connection to the master device lost |
| 58 | Grid CT clamp lost |

### Libbi status (`sta`)

The library and the app name some codes differently, such as 51, 53 and 55. No Libbi was available to check which is right. An empty cell means that it has no name for the code.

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

These codes come from the user manual. The names are the library's:

| Code | Library |
| --- | --- |
| 58 | Generation CT Polarity |
| 101 | Battery Empty |
| 151 | Inverter Undervoltage |
| 152 | Inverter Overvoltage |
| 153 | Inverter Under Frequency |
| 154 | Inverter Over Frequency |
| 157 | Battery Undervoltage |
| 158 | Battery Voltage Low |
| 159 | Battery Voltage High |
| 160 | Overload |
| 161 | GFCI Over Threshold |
| 163 | Fan Fault |
| 164 | Bat Under Capacity |
| 165 | BMS Discharge Over Current |
| 166 | BMS Charge Over Current |
| 167 | BMS Over Voltage |
| 168 | BMS Over Temperature |
| 169 | BMS Discharge Temperature Low |
| 170 | Battery Voltage Imbalance |
| 171 | BMS Communications Fault |
| 172 | BMS Under Voltage |
| 173 | BMS Charge Temperature Low |
| 174 | BMS Voltage High |
| 175 | BMS Temperature High |
| 176 | Grid CT Polarity |
| 184 | Controller Undervoltage |
| 185 | Controller Overvoltage |
| 186 | Controller Under Frequency |
| 187 | Controller Over Frequency |
| 190 | BMS Calibrating |
| 201 | Soft Timeout |
| 202 | Internal Voltage Short |
| 203 | GFCI Sensor Fault |
| 205 | Bus Low Fault |
| 206 | Bus High Fault |
| 207 | Bus Short Fault |
| 208 | PV ISO Under |
| 209 | PV Input Short Circuit |
| 210 | Bypass Relay Fault |
| 211 | Inverter Overcurrent |
| 212 | Inverter DC Over |
| 213 | Ambient Over Temperature |
| 214 | Sink Over Temperature |
| 215 | Grid Relay Fault |
| 216 | Discharge Overcurrent |
| 217 | Charge Overcurrent |
| 219 | Inverter Abnormal |
| 220 | EPS Relay Fault |
| 232 | SCI Fault |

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
| `U` | Unknown ? |

### Lock settings (`lck`)

A sum of these values:

| Value | Meaning | Library |
| --- | --- | --- |
| 1 | Locked now | `locked` |
| 2 | Lock when plugged in | `lock_when_pluggedin` |
| 4 | Lock when unplugged | `lock_when_unplugged` |
| 8 | Charge when locked | `charge_when_locked` |
| 16 | Charge session allowed | `charge_session_allowed` |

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
