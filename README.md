# Drum Interlock Lab

A Zephyr control experiment for a virtual washing drum. The same C state machine runs inside the Feather build, Zephyr's native simulator, the Python replay tool and the browser console.

Open the [offline console](console/index.html). It starts paused in **HEATING** at 4 s with a 30 °C target. With **Door opened** selected, choose **Inject next tick**. At 5 s the controller latches FAULT and all five requests switch off. Restart clears the virtual machine. To compare a slower detector, select **Water sensor stuck** and choose **Replay fault**. The reported level stays at zero while the modeled reservoir fills.

## Mechanical Observability

[Open the 3D workbench](https://jorgescu.github.io/instruments/mechanical/) · [Inspect inputs, measurements and reproduction](mechanical/README.md)

Hold the independent C trace at SPIN and move the eccentric drum through 36 measured poses. Neither model drives the other.

## Run or inspect

| Entry point | What it exercises |
|---|---|
| [Console](console/index.html) | Browser-local WebAssembly, target selector, fault replay, manual step and sensor history |
| [Transition table](core/controller.c) | Ordered guards, phase transitions and five virtual requests |
| [Plant and sensors](simulator/plant.c) | Deterministic one-second update with a seeded initial condition |
| [Zephyr adapter](firmware/src/main.c) | Timer, four-slot message queue, deferred work and stack observation |
| [Reference traces](fixtures/normal.json) | Tick-by-tick evidence, including idle, for the supplied seed |
| [Safety model](docs/safety-model.md) | Detection rules, deadlines, limitations and invariant tests |
| [Hardware evidence](docs/hardware-evidence.md) | Historical board configuration, source attribution and build boundaries |

```sh
python3 simulator/run.py --case NORMAL --output nominal.json
python3 simulator/run.py --case OPEN_DOOR --seed 7 --target 30 --output door.json
python3 -m unittest discover -s tests -p 'test_*.py' -v
node tests/wasm_parity.mjs
```

The Python CLI uses a host C11 compiler and the standard library. The test suite also needs jsonschema and Node.js. A custom scenario file is accepted by `--scenario`. Its contract is [scenario v1](schemas/scenario.json), and all emitted frames follow [telemetry v1](schemas/telemetry.json). All faults, temperatures, water levels, speeds and commands in these traces are simulated.

## Build and run Zephyr

Use a Zephyr v4.2.0 west workspace with its matching modules. The recorded ARM build used the GNU arm-zephyr-eabi toolchain from Zephyr SDK 0.17.2. Standard SDK installations can select the SDK normally. Run the following in a configured west workspace, setting LAB to the absolute path of this extracted project.

```sh
west build -b adafruit_feather_nrf52840 -s "$LAB/firmware" -d build-feather
ZEPHYR_TOOLCHAIN_VARIANT=host west build -b native_sim/native/64 -s "$LAB/firmware" -d build-native
build-native/zephyr/zephyr.exe -no-rt -stop_at=225
ZEPHYR_TOOLCHAIN_VARIANT=host west build -b native_sim/native/64 -s "$LAB/tests/ztest" -d build-test
build-test/zephyr/zephyr.exe -no-rt
```

The firmware adapter runs the nominal virtual experiment, with GPIO, PWM and sensor drivers disabled. Its only output is telemetry on the configured console. The browser has no device, serial or network control path.

## Rebuild the offline console

The repository includes the compiled module. To regenerate it with Zig 0.14.1 from this directory:

```sh
zig cc --target=wasm32-freestanding -Oz -fno-builtin -nostdlib -Wl,--no-entry -Wl,--export=reset_model -Wl,--export=step_model -Wl,--export=read_model -Icore -Isimulator core/controller.c simulator/plant.c simulator/abi.c -o console/model.wasm
python3 tools/build_console.py
```

[Model assumptions and results](docs/sim-assumptions.md) · [Controller sequence](docs/safety-model.md) · [Historical evidence](docs/hardware-evidence.md)

## Telemetry receiver

The [telemetry module](telemetry/README.md) runs this C plant through a bounded HTTP receiver and a read-only state estimator. Five seeded transport experiments compare the plant clock and receiver clock and export the associated evidence.

## Verification

Faults latch in the simulated controller and disable the outputs. [Verification commands, release controls and evidence boundaries](docs/ci-and-supply-chain.md). Hosted CI status awaits a run on the intended repository.

[Reproduce the benchmark and inspect its raw output](benchmarks/README.md).


## Public snapshot provenance

This source snapshot is based on archived development revision `27f6183c5ca47daa69257489d67e356f1f43eebc`. The archived revision and historical tags cited above may not be reachable from the new public repository. Historical test and benchmark figures describe the recorded environment; hosted CI must be checked independently. No outbound open-source license has been assigned.

The original team firmware, images and report are not included. The separate lab is a simulation, not hardware safety certification.

### Inspect a transition in space

[Open the spatial twin](https://jorgescu.github.io/work/geometry-lab/?case=drum).
The independent [scenario worker](console/scenarios.mjs) runs the published C
module and returns a schema-v1 simulation record. Test it with
`node tests/scenarios.mjs`. The new workbench uses parameterized illustrative
geometry. Its door pose and command highlighting consume samples without
feeding geometry back into the controller. There is no hardware connection.
