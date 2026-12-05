# Drum telemetry

At 12 seconds the virtual drum is washing. Disconnect its telemetry for eight samples and the receiver can only say **Unknown**. Freeze the temperature probe instead and the receiver still sees agitation while the thermometer repeats 20.2 °C. Both experiments use the same plant and the same seed.

## Run it

From the repository root, with Python 3.11+ and a C11 compiler available as `cc`, run the following. The core simulation and local server use the Python standard library. The recorded environment was Linux x86-64, CPython 3.12.16 and SQLite 3.53.1.

```sh
python -m telemetry replay --seed 7 --out runs/seed7
python -m telemetry serve --case disconnect --speed 1 --db session.db
```

Open `runs/seed7/index.html` for offline replay. To see the transport operating, visit the loopback address printed by the server and select **Source → Live gateway**. The C simulator sends observation JSON to the local HTTP endpoint. An independent receiver clock detects silence. A fresh database starts a new experiment. Reopening a completed named session preserves its observations. Use `--case manual` with a fresh database to submit your own synthetic observations. Manual mode omits plant truth. The local process clock starts at session origin (or the last persisted tick on restart). Stop the server with Ctrl+C.

Change the transport scenario, duration and sensor channel, or scrub the receiver clock. The hosted and standalone HTML support recorded replay. The live controls are available on the local gateway. **Export trace** downloads either the replay's input stream and displayed rows or the full live receiver journal. Rebuild either export into an unused database path.

```sh
python -m telemetry verify-log runs/seed7/reorder.json rebuilt.db
python -m telemetry backup session.db backup.db
python -m unittest discover -s telemetry/tests -v
python -m telemetry.tests.benchmark
```

The nominal run and four faults at three durations produce 13 profiles. Stage output in a fresh directory. Repeated identical exports are safe. The delivered traces cover ticks 0–30 of the MP-07 cycle, followed by two seconds for the reorder window to drain. The underlying plant separately has full-cycle regression fixtures.

| Standard profile, seed 7 | Observation |
| --- | --- |
| Nominal | 31 observations applied; the receiver lags the plant by the two-second reorder window. |
| Disconnect | Sequences 7–14 are absent. The receiver enters Unknown at 11 s and recovers at 17 s. |
| Stuck probe | The temperature sample counter freezes while packets and motor readings advance. The receiver raises PROBE_STUCK at 9 s and clears it at 17 s. |
| Burst delivery | Seven queued observations arrive within 48 ms. Six are already late. A separate regular arrival also falls in the 100 ms burst window. |
| Out of order | Sequence 7 arrives after 8 and is reordered. A retransmission of 8 is recorded once as a duplicate. Sequence 10 arrives outside the window and cannot rewrite the estimate. |

[Architecture and decision record](docs/architecture.md) · [Event contract and recovery](docs/telemetry.md) · [Trust boundary](docs/threat-model.md)
