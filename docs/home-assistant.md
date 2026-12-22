# Home Assistant

[ha-myenergi](https://github.com/CJNE/ha-myenergi) is the Home Assistant integration built on this library. This page explains which part of the library is behind each feature. To install, configure or remove the integration, follow the [ha-myenergi README](https://github.com/CJNE/ha-myenergi#readme).

It describes the integration's `main` branch in December 2026. Each ha-myenergi release pins one exact pymyenergi version in its `manifest.json`, so a new library feature reaches Home Assistant only after that pin is raised.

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

At startup, the integration passes Home Assistant's shared httpx client to `Connection`. It creates the `Connection` in a worker thread, because the app login blocks.

## Data updates

Every 60 seconds by default, one update calls:

1. `client.refresh()`: one request for all devices. With an app login, two more per Libbi, and one more per Zappi from pymyenergi 0.3.0.
2. `client.refresh_history()`: one request per Zappi, Eddi and Libbi, for the energy since local midnight.

The tariff is read separately, once an hour.

## Entities

### Hub

| Entity | Library property |
| --- | --- |
| Power grid, Power import, Power export | `client.power_grid` |
| Power generation, Power charging, Power battery | `client.power_generation`, `power_charging`, `power_battery` |
| Home consumption | `client.consumption_home` |
| Voltage grid, Frequency grid | `client.voltage_grid`, `frequency_grid` |
| Grid import today, Grid export today | `client.energy_imported`, `energy_exported` |
| Generated today, Green energy today | `client.energy_generated`, `energy_green` |
| Tariff sensors (app login) | Read through `Connection`, see [Backend APIs](api.md#account-api) |

The library also has `client.hub` for the tariff, which the integration does not use yet.

### All devices

Serial number, firmware, last update time, and power for each CT clamp. The Zappi and Eddi also have the energy of today for each CT clamp.

### Zappi

| Entity | Library property or method |
| --- | --- |
| Status, Plug status, Charge added session | `status`, `plug_status`, `charge_added` |
| Energy used today, Green energy today | `energy_total`, `energy_green` |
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
| Status, Active Heater, Energy consumed session | `status`, `active_heater`, `consumed_session` |
| Energy used today, Green energy today | `energy_total`, `energy_green` |
| Temperature sensors, if fitted | `temp_1`, `temp_2` |
| Operating Mode (select) | `status`, `set_operating_mode()` |
| Heater Priority, Device Priority (number) | `set_heater_priority()`, `set_priority()` |
| Relay 1, Relay 2 | `r1a`, `r2a` |

### Libbi

| Entity | Library property or method |
| --- | --- |
| Status, SoC, Battery size, Inverter size, Voltage, Frequency | `status`, `state_of_charge`, `battery_size`, `inverter_size`, `supply_voltage`, `supply_frequency` |
| Battery charge and discharge, grid import and export, solar generation today | `battery_charge`, `battery_discharge`, `grid_import`, `grid_export`, `generated` |
| Operating Mode (select) | `local_mode`, `set_operating_mode()` |
| Device Priority (number) | `set_priority()` |
| Charge target, Charge Target (%) (app login) | `charge_target`, `set_charge_target()` |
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
| `myenergi.set_tariff_prices`, `myenergi.set_energy_tariff` | Sent through `Connection`, see [Backend APIs](api.md#account-api) |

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

Zappi and Libbi export margin, Zappi smart charging delay and its cancel command, and tamper flag.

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
| Separate errors for a wrong login and a failed connection | Yes, except for the first app login. See [Errors](library.md#errors) |
| Async | Mostly. The app login blocks, so create the `Connection` in a thread |
| No stored tokens | Yes, they are only kept in memory |
| Values passed on without interpretation | Mostly. Units are scaled, codes become names, and home consumption is calculated |

To test a local copy of the library in a Home Assistant development environment, install it with `pip install -e ../pymyenergi` and start Home Assistant with `--skip-pip-packages pymyenergi`.
