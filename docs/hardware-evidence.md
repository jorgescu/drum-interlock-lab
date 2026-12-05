# Evidence behind the hardware case study

The original team project is Wason1797/washing_machine_control, frozen at commit `9ab30a8b70a143c8acffc88cd1027a44b6c29795`. GitHub maps commit `cc6f410dcedfa78c01b8ec5c031ffdce53ff6154` to jorgescu. It adds the Python serial reader and ignore rules. The controller, report, figures and logs are team artifacts. This new experiment has a separate local history.

| Element | Evidence in the recovered work | Current verification |
|---|---|---|
| Feather nRF52840 | Team README and report; board family described on report pp. 7–8 | Unmodified source cross-built for adafruit_feather_nrf52840 with the legacy-named overlay explicitly selected |
| Temperature sensor | Compatible node maxim,ds18b20, 1-Wire serial bus, enabled DS18B20 driver. Report names DS18B20 | Driver present in generated configuration; physical sensor unexamined |
| Motor/thermal outputs | Historical devicetree declares two PWM peripherals, a heater GPIO, speed input and UART. Report identifies 12 V heating and TB6612FNG or equivalent | Logical connections recovered; voltage, pin routing, driver part and physical protections unverified |
| Telemetry | Five archived run logs and a serial reader. Historical report includes prototype and thermal setup figures on p. 8 | Artifacts inspected; capture identity, firmware hash, test conditions and calibration have no independent chain of custody here |
| Historic control behavior | Temperature selection, heat, wash, rinse, spin and stop. Speed is counted in a sample interval; motor requests use phase-specific factors | At this revision the integral accumulation is commented out and the speed-reading routine records RPM. A fully active PID or closed-loop speed regulator cannot be attributed from those labels alone |
| Recovery limits | Historical acquisition/SDK lock, as-built board revision and physical wiring have no matching current device | Cross-build compatibility, simulation, historical observations and HIL are tracked independently |

The historical overlay filename matches the upstream Zephyr board name for the nRF52832. The recovered README, report and referenced ports point to the nRF52840 project. The explicit nRF52840 target and overlay both resolved and linked in the replay. The choice verifies compatibility under Zephyr 4.2.0; it does not identify which package versions the team originally used.

Historical firmware review also found that the temperature work handler uses its sample after a read helper can return an error. The new controller takes an explicit validity bit. Door and level guards, fill/drain behavior and fault latching belong to this independent model. Republishable permissions for the team firmware and imagery were not established.

```mermaid
flowchart TD
    T["DS18B20"] -->|1-Wire| F["Feather nRF52840"]
    E["Speed input"] --> F
    F -->|PWM| M["Motor output stage"]
    F -->|PWM and GPIO| H["Heater output stage"]
    F -->|UART| R["Serial reader"]
```

This diagram records software-facing interfaces. Physical supply connections and wiring are not specified.
