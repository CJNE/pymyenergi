# Home Assistant

[ha-myenergi](https://github.com/CJNE/ha-myenergi) is the Home Assistant integration built on this library. This page explains which part of the library is behind each feature. To install, configure or remove the integration, follow the [ha-myenergi README](https://github.com/CJNE/ha-myenergi#readme).

It describes the `main` branch of both projects on 24 December 2026, where ha-myenergi pins pymyenergi 0.3.3. The latest release can differ. Changes that are still in review are listed under [Not merged yet](#not-merged-yet).

## How it works together

```
Home Assistant  ->  ha-myenergi  ->  pymyenergi  ->  myenergi cloud  ->  hub  ->  devices
```

- ha-myenergi handles setup, entities and actions.
- pymyenergi handles logins, requests, decoding and errors.
- There is no local connection: without internet or the myenergi cloud, the entities become unavailable.

## Setup

| Field | Library argument |
| --- | --- |
| Hub serial number and API key | `username` and `password` of `Connection` |
| App email and password (optional) | `app_email` and `app_password` of `Connection` |

The integration passes Home Assistant's shared httpx client to `Connection`, with `lazy_app_login=True`. Creating the connection then does not go online, and a failing app login cannot stop the devices.

## Data updates

| What | How often | Library method |
| --- | --- | --- |
| Devices | Every 60 seconds by default, at least 10 | `client.refresh()`: one request for all devices |
| Devices after a command | After 5, 10 and 15 seconds | `client.refresh()` |
| Energy of today, since local midnight | Every 5 minutes | `client.refresh_history()`: one request per Zappi, Eddi and Libbi |
| App settings (app login) | At most every 5 minutes | Part of `client.refresh()`: one request per Zappi, three per Libbi |
| Tariff (app login) | Every hour | `Hub`, see [Hub](library.md#hub) |

- A failed energy read keeps the last values.
- A device that is missing from the replies for 5 minutes becomes unavailable (`missing_since`).
- A value the library does not know shows as unknown.

## Entities

### Hub

| Entity | Library property |
| --- | --- |
| Grid power, Grid import power, Grid export power | `client.power_grid` |
| Solar generation power, Total charging power, Battery power | `client.power_generation`, `power_charging`, `power_battery` |
| Home power | `client.consumption_home` |
| Grid voltage, Grid frequency | `client.voltage_grid`, `frequency_grid` |
| Grid import energy today, Grid export energy today | `client.energy_imported`, `energy_exported` |
| Solar generation energy today, Green energy today | `client.energy_generated`, `energy_green` |
| Firmware, Serial number | `client.firmware_version`, `serial_number` |

### Account

Needs the app login.

| Entity | Library method |
| --- | --- |
| Energy supplier, Energy tariff | `Hub.current_provider()` |
| Import price | `Hub.price_schedules()`, or `Hub.price_intervals()` for a dynamic tariff |

### All devices

| Entity | Library property |
| --- | --- |
| Last seen | `date`, `time` |
| Firmware, Serial number | `firmware_version`, `serial_number` |
| Power of each CT clamp in use, such as CT1 internal load power | `ct1.power` to `ct6.power` |
| Power per kind of clamp, such as Internal load power | `ct_groups` |
| Energy today per kind of clamp (Zappi, Eddi) | `history_data` |

### Zappi

| Entity | Library property or method |
| --- | --- |
| Status, Plug status, Charge added session | `status`, `plug_status`, `charge_added` |
| Consumed energy today, Green energy today | `energy_total`, `energy_green` |
| Charge Mode (select) | `charge_mode`, `set_charge_mode()` |
| Phase Setting (select) | `num_phases`, `set_phase_setting()` |
| Minimum Green Level (number) | `minimum_green_level`, `set_minimum_green_level()` |
| Device Priority (number) | `priority`, `set_priority()` |
| Boost amount, Smart boost amount, PWM, Number of phases | `boost_amount`, `smart_boost_amount`, `pwm`, `num_phases` |
| Locked, Lock when Plugged In, Lock when Unplugged, Charge When Locked | `locked`, `lock_when_pluggedin`, `lock_when_unplugged`, `charge_when_locked` |
| Boosting Manual, Update available | `bsm`, `update_available` |

### Eddi

| Entity | Library property or method |
| --- | --- |
| Status, Active heater, Consumed energy session | `status`, `active_heater`, `consumed_session` |
| Consumed energy today, Green energy today | `energy_total`, `energy_green` |
| Temperature sensors, if fitted | `temp_1`, `temp_2` |
| Operating Mode (select) | `status`, `set_operating_mode()` |
| Heater Priority, Device Priority (number) | `set_heater_priority()`, `set_priority()` |
| Relay 1, Relay 2 | `r1a`, `r2a` |

### Libbi

| Entity | Library property or method |
| --- | --- |
| Status, State of charge, Battery size, Inverter size, Voltage, Frequency | `status`, `state_of_charge`, `battery_size`, `inverter_size`, `supply_voltage`, `supply_frequency` |
| Battery charge, battery discharge, grid import, grid export and solar generation energy today | `battery_charge`, `battery_discharge`, `grid_import`, `grid_export`, `generated` |
| Operating Mode (select) | `local_mode`, `set_operating_mode()` |
| Device Priority (number) | `set_priority()` |
| Charge target energy (sensor), Charge Target (%) (number) (app login) | `charge_target`, `set_charge_target()` |
| Charge from grid (switch, app login) | `charge_from_grid`, `set_charge_from_grid()` |

## Actions

| Action | Library method |
| --- | --- |
| `myenergi.myenergi_boost` | `Zappi.start_boost()` |
| `myenergi.myenergi_smart_boost` | `Zappi.start_smart_boost()` |
| `myenergi.myenergi_stop_boost` | `Zappi.stop_boost()` |
| `myenergi.myenergi_unlock` | `Zappi.unlock()` |
| `myenergi.myenergi_eddi_boost` | `Eddi.manual_boost()` |
| `myenergi.myenergi_libbi_charge_target` | `Libbi.set_charge_target()`, in Wh |
| `myenergi.set_tariff_prices`, `myenergi.set_energy_tariff` | `Hub.save_price_schedules()`, `Hub.save_location()` |

Example: boost with 5 kWh when a button is pressed.

```yaml
automation:
  - alias: "Boost the car"
    triggers:
      - trigger: state
        entity_id: input_button.boost_car
    actions:
      - action: myenergi.myenergi_boost
        target:
          entity_id: select.zappi_charge_mode
        data:
          amount: 5
```

## In the library, not yet in Home Assistant

- Export margin of the Zappi and Libbi
- Zappi smart charging delay and its cancel command
- Zappi cover removed (`being_tampered_with`)

## Not merged yet

These ha-myenergi changes are in review. Names can still change.

| Change | Library | Pull request |
| --- | --- | --- |
| Consistent names for controls and binary sensors, such as Charging mode, Phase switching, Manual boost and Charge target | | [957](https://github.com/CJNE/ha-myenergi/pull/957) |
| Zappi: Smart boost, Timed boost, Smart boost ready by | `bss`, `bst`, `smart_boost_start_hour`, `smart_boost_start_minute` | [966](https://github.com/CJNE/ha-myenergi/pull/966) |
| Zappi: Plugged in, Charging | `plugged_in`, `is_charging` | [952](https://github.com/CJNE/ha-myenergi/pull/952) |
| Zappi: Problem, Last error, Clear last error | `fault` | [953](https://github.com/CJNE/ha-myenergi/pull/953) |
| Zappi: Status with the texts of the myenergi app | `app_status` | [954](https://github.com/CJNE/ha-myenergi/pull/954) |
| Zappi: Active boost | `active_boost` | [955](https://github.com/CJNE/ha-myenergi/pull/955) |
| Every device linked to the hub, and a device of its own for external CT clamps | | [963](https://github.com/CJNE/ha-myenergi/pull/963), [965](https://github.com/CJNE/ha-myenergi/pull/965) |
| Libbi inverter size in kW | `inverter_size` | [939](https://github.com/CJNE/ha-myenergi/pull/939) |
| House figures on the hub only, for new installs | | [964](https://github.com/CJNE/ha-myenergi/pull/964) |

952 to 955 also need a pymyenergi release after 0.3.3.

## Known limitations

- It only polls: a change in the app shows up at the next update.
- A command is accepted by the cloud before the device acts on it.
- Devices controlled by Octopus Energy are not supported by the integration.
- The APIs are undocumented and can change without warning.

## Troubleshooting

1. Check that the myenergi app works.
2. Try the same login outside Home Assistant: `myenergi --skip-oauth overview`. See [Command line](cli.md).
   - It fails too: the problem is the login, the myenergi cloud or this library.
   - It works: report it to [ha-myenergi](https://github.com/CJNE/ha-myenergi/issues).
3. Turn on debug logging and look for the reason. Remove serial numbers before sharing the log.

```yaml
logger:
  logs:
    custom_components.myenergi: debug
    pymyenergi: debug
```

## Home Assistant's library guidelines

How pymyenergi compares with [Build a Python library](https://contributors.home-assistant.io/core/integrations/api-library/) and the [dependency transparency](https://contributors.home-assistant.io/core/quality-scale/dependency-transparency/) rule:

| Guideline | Status |
| --- | --- |
| Open source license, stated in the package | Yes, MIT |
| Public repository and issue tracker | Yes |
| Published to PyPI by a public workflow, from a matching tag | Yes, the workflow checks the tag |
| Caller can pass in the web session | Yes, `asyncClient`. It is httpx, not the recommended aiohttp |
| Separate errors for a wrong login and a failed connection | Yes. See [Errors](library.md#errors) |
| Async | Mostly. The app login blocks at creation, unless you use `lazy_app_login=True` |
| No stored tokens | Yes, they are only kept in memory |
| Values passed on without interpretation | Mostly. Units are scaled, codes become names, and home consumption is calculated |

To test a local copy of the library in a Home Assistant development environment, install it with `pip install -e ../pymyenergi` and start Home Assistant with `--skip-pip-packages pymyenergi`.
