# State machine and interlocks

The controller reads one sample, evaluates faults, takes at most one transition, then derives fresh requests. The outputs start each step at zero. FAULT latches the first reason and clears all commands. COMPLETE waits for a new experiment. Resetting the browser creates a new simulated plant.

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> FILLING: start with empty tank and stopped drum
    FILLING --> HEATING: level at least 60 percent
    HEATING --> WASH: selected temperature reached
    WASH --> RINSE: 65 s
    RINSE --> DRAIN: 45 s
    DRAIN --> SPIN: tank empty and drum near rest
    SPIN --> STOPPING: 60 s
    STOPPING --> COMPLETE: measured speed at most 5 rpm
    HEATING --> FAULT: invalid probe or open door
    FILLING --> FAULT: fill timeout
    DRAIN --> FAULT: drain timeout
    SPIN --> FAULT: unexpected water
```

Global guards also apply in other active states. The diagram shows representative fault edges. The complete rules are in [controller.c](../core/controller.c).

| Condition | Model response |
|---|---|
| Door opens during a cycle; invalid probe; temperature reaches 48.0 °C | Immediate FAULT on the sampled tick |
| Level falls below 40% during heating, wash or rinse | Immediate WATER_LOST |
| Fill fails to reach 60%, or drain fails to reach at most 5% | Fault after 12 s in that phase |
| Heating does not reach target | Fault after 30 s in heating |
| Drum reads below 10 rpm after a drive request | Fault on the third consecutive deficient sample |
| Spin sees water above 5%, sample is outside allowed ranges or clock loses a step | Fault on that update |
| Motor has not coasted to at most 5 rpm after 12 s of stopping | STOP_TIMEOUT |
| Kernel event queue is full | ISR-safe nonblocking put latches event loss. The worker consumes the flag and trips the control core on its next update |

The heater-request invariant requires state HEATING, a closed door, a valid temperature below target and a reported level of at least 40%. A fault removes inlet, heater, agitation, pump and spin requests together. Zero request describes the software command. Stored heat, water and rotor inertia are physical phenomena and need different evidence. The model freezes at the terminal sample. It cannot certify the eventual physical outcome.

The adapter uses the Zephyr system workqueue. Timer expiry only enqueues a one-byte token and submits work. The bounded queue has four slots. The model and formatted console output run in worker context. The ztest queue case fills an actual k_msgq, exercises a rejected fifth put, and verifies shutdown while heating. Thread priority, high-water observation and firmware image size are recorded in the private build evidence. Native stack headroom cannot stand in for measurement on ARM.

A single probe can report a plausible but false temperature or level. Redundant sensing, wiring faults, independent thermal cutoffs, mechanical interlocks, actuator failure and output energy after shutdown remain outside the controller's validation. Hardware-in-the-loop work requires a separately supervised, approved setup with disconnected or inert loads and independent observation of shutdown. No energized bench procedure is part of this package.
