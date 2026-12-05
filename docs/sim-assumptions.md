# Simulation assumptions and results

The plant advances one virtual second per tick. It applies the previous requests, samples simulated sensors, then invokes the C controller to generate the next requests. Integer arithmetic makes the host and WebAssembly paths directly comparable. The seed affects the initial temperature, fill rate and heating slope. The demo fixes it to 7, and the CLI accepts 0–65,535.

The tank level ranges from 0 to 100. At seed 7 the virtual inlet adds 20 percentage points each second, a working pump removes 22, and heating adds 1.7 °C per second. The speed profile approaches 105, 75 or 240 rpm for wash, rinse or spin with bounded acceleration and deceleration. Cooling, flow pressure, load mass, measured heat capacity, sensor lag and mechanical dynamics are uncalibrated. A fault injection selects one persistent disturbance; a subsequent injection can select another until the FAULT latch trips. The browser's Replay fault action resets first.

Targets of 25, 30, 35 and 40 °C and washing/rinsing/spinning durations of 65/45/60 s are grounded in the recovered source. Fill/drain rates, speed targets, fault thresholds and stopping behavior are modeling choices. The team report and raw data have not been used to calibrate these values.

| Seed 7, target 30 °C | Injection phase | Final tick | Observed outcome | On board |
|---|---|---:|---|---|
| Nominal | — | 187 | COMPLETE, stopped, all requests off | Unmeasured |
| Level stuck low | Filling | 13 | LEVEL_TIMEOUT | Unmeasured |
| Overtemperature | Heating | 5 | TEMP_HIGH | Unmeasured |
| Door opened | Heating | 5 | DOOR_OPEN | Unmeasured |
| Motor stalled | Wash | 13 | NO_ROTATION | Unmeasured |
| Probe disconnected | Heating | 5 | TEMP_INVALID | Unmeasured |
| Queue overflow signal | Heating | 5 | EVENT_LOSS | Unmeasured |
| Blocked drain | Drain | 132 | DRAIN_TIMEOUT | Unmeasured |
| Water lost | Heating | 5 | WATER_LOST | Unmeasured |
| Ineffective heater | Heating | 34 | HEAT_TIMEOUT | Unmeasured |

Every reference fault ends with command mask zero. The repo contains 414 frames across the ten fixtures, including an initial IDLE record in each. The native Zephyr adapter emits 187 post-step records for the nominal run. Logical response on the injection tick gives no bound on a real sensor's response time, scheduler latency or actuator shutdown time.
