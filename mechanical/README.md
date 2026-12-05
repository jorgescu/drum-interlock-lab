# Mechanical Observability

[Inspect physical constraints](https://jorgescu.github.io/instruments/mechanical/) · [When Software Is Correct but Geometry Is Not](https://jorgescu.github.io/instruments/mechanical/#study) · [Agent Trace Lab](https://github.com/jorgescu/agent-trace-lab)

Open [index.html](index.html) directly for offline replay. Orbit, pinch or select a part. **Locate gap** looks down the axis at a witness. **Compare nominal** swaps the complete record while keeping the check, camera and angle or fraction of the available travel. The summary is the case verdict. The large reading belongs to the selected check or pose. Try the local minimum field near an observed distance. It scores the stored number without changing the recorded requirement, execution or case. Geometry changes are bounded to measured presets. Continuous shaft playback is a display interpolation on a tested path.

## Reproduce on a CPU

From the repository root, with Git, CPython 3.12 and a POSIX shell:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r mechanical/requirements.txt
runout doctor --device cpu --json
python mechanical/verify.py --out replay.json
EVIDENCE=replay.json python mechanical/test_verify.py
python mechanical/build.py --evidence replay.json --out replay.html
python mechanical/export.py NOMINAL_ASSEMBLY obj
runout verify obj/pair.json --device cpu --json
```

Use any ID from [geometry.py](geometry.py) with a new export directory. OBJ output retains the original vertices. The native Runout manifest isolates the drum pair at zero. Use verify.py for the complete experiment matrix. The open mesh is deliberately exported without a manifest. CLI exit codes are 0 for pass, 1 for geometric failure and 2 for invalid invocation/input. The adapter uses Python API returns, with no per-call process exit code. Unexpected exceptions stop generation with a nonzero exit. A deliberate open solid yields a structured ERROR before downstream queries.

To test the exact distribution, rebuild from the recorded JSON:

```sh
python mechanical/test_verify.py
python mechanical/build.py
python -m pip install playwright==1.62.0
python -m playwright install chromium
python mechanical/browser.py
```

Alternatively set CHROMIUM to an existing Chromium executable. CI builds on Linux, verifies archived and fresh results, compares the HTML byte for byte and retains the fresh measurements separately. The browser needs JavaScript and Canvas 2D. It has no external scripts, fonts, solver, network requests or actuator interface.

## Model and rules

Right-handed XYZ in mm. +Z points toward the door. Each closed (radius, Z) profile revolves counterclockwise as seen from +Z. Polygons start at +X, have 36 facets and vertices rounded to 10 decimal places. This defines the mesh itself. No tolerance to an ideal CAD body is assumed. End faces include triangles. SHA-256 keys address shared indexed meshes in [evidence.json](evidence.json). The viewer uses those same triangles with a CPU depth buffer. It changes visibility, adds hatched display caps, omits remote bands in wall detail and moves components apart in exploded view. The overlay stays visible through parts. The amber clash solid is a separate Manifold Boolean checked against Runout volume.

| Component | Inner / outer radius | Z interval |
|---|---|---|
| Drum | 22 / 26 | −17 to 17 |
| Housing | 30 / 33 | −21 to 21 |
| Shaft | 0 / 5 | −25 to 18 |
| Bearing interfaces | 7 / 12 | −19 to −13 and 10 to 16 |
| Stop ring | 3.5 / 8 | −32 to −31 |
| Opening | 24 / 33 | 21 to 24 |
| Door and bezel | 0 / 27 and 27 / 31 | 24 to 26 and 24 to 27 |
| Four mounting sleeves | 1.6 / 3.5 | −22 to 22 at (±26, ±26) |

Static separation is required for drum/housing (2 mm) and shaft/each bearing (1 mm). Housing/opening, opening/door, opening/bezel and door/bezel can touch. Other static pairs are outside the contract. The ring parks at x = −22 unless installed. All other parts are obstacles in the −Z withdrawal query at pose zero. No sliding exemptions. Shaft offset is parallel translation, with no tilt. The isolated drum, mounts and bores illustrate spatial relationships. They do not transmit torque or model bearing loads.

| ID | Change | Independent expectation |
|---|---|---|
| NOMINAL_ASSEMBLY | Centered, ring parked | PASS |
| INSUFFICIENT_CLEARANCE | Drum +3 X | FAIL, separated |
| SHAFT_MISALIGNMENT | Shaft +1.6 X | FAIL at both bores |
| ECCENTRIC_ROTATION | Bias and orbit radius both 1.6 | FAIL at zero, pass at 180° |
| GEOMETRIC_INTERFERENCE | Drum +5 X | FAIL, positive overlap |
| BLOCKED_DISASSEMBLY | Ring centered, 64 mm requested | FAIL at ring |
| THIN_WALL | Outer radius 30.75 over −6 to +6 | FAIL below 2 mm |
| INVALID_GEOMETRY | Omit last drum triangle | ERROR, open boundary |
| SHORT_TRAVEL | Ring installed, 3 mm requested | FAIL on automatically extended path |

## Evidence boundaries

[Schema v1](schema.json) is separate from scenario and telemetry v1. The reference contains inputs, per-mesh SHA-256, model-name map digest, pose matrices, measurements, engine and source hashes, limits, timings and raw API dictionaries. Hash input uses sorted compact Python JSON in UTF-8 without NaN. A geometry hash covers the pose-zero meshes. Pose matrices and travel are separate inputs. Timing fields vary between executions. Tied witnesses can move across platforms. Physical margins are signed value minus required value. Nonfinite JSON is rejected. Missing fields or nulls are unavailable. Status precedence is ERROR, FAIL, UNKNOWN, NOT EVALUATED, PASS. Unrequested checks are absent. No result is inferred for other poses or meshes.

Separation uses FP64 mesh distance. Static contact tolerance is 10⁻⁶ mm and Boolean tolerance 10⁻⁶ mm³. The adapter also rejects positive overlap or detected penetration. Threshold differences within ±10⁻⁶ mm are UNKNOWN. Open meshes may be queryable upstream but cannot supply reliable solid overlap. The watertight gate is necessary and insufficient for arbitrary geometry. No user file upload is supported.

The rotating drum starts with center (bias + orbit, 0). Its matrix rotates about Z through (bias, 0). Only the nominal and eccentric cases have 36 measured angles, every 10° from zero. All other checks use the starting pose. Wall scanning uses 2,048 rays, midpoint confirmation, 20° maximum opening, 30° crease angle and 0.05 mm inset. A minimum hit is an observation. Only rigid linear withdrawal uses a continuous path check. Runout can extend travel beyond the request. Its inward stop and our reverse-pair stop remain separate in the record. The short request's replay continues to first contact on the extended path.

The C reference traces supply states, plant level, sensor values and actuator requests. No RPM integration, physical correlation, firmware changes, or safety certification. The control timeline and geometry selector share a display and advance independently.

## Verification and timing

[Original outputs](results/) include the FP64 diagnostic, official fixture, native manifest, baseline, analytical tests and headless timings. The official example was generated with nanocct 8.0.2.1 from the pinned upstream checkout using `python -m examples.fixtures_cad --out ../example`. On `tight_slide_fixture`, `runout check` on CPU reports flush at the seat, failing a 0.03 mm requirement (official.json, exit 1) and passing zero (flush.json, exit 0). Upstream CPU fallback and rigid-pose tests passed. CUDA, hardware, Zephyr rebuilds and a physical iPhone were not exercised.

The benchmark is one process with a warm Warp disk cache. The first case includes lazy setup. The bundle records the host, versions, per-case triangle count, elapsed milliseconds for generation, loading, each pair with witnesses, pose batch with witnesses, withdrawal and wall scanning. Total time ends before JSON serialization and validation. Browser measurements cover file navigation through observed first scene and 30 synchronous CPU redraws per viewport. They exclude compositing and network. The measurements describe this host only.

## Attribution

[Axial Compute Runout 0.1.0](https://github.com/Axial-Compute/runout/tree/bc1fa5e0d919429add1164e8ed535d0f01096407) · [Apache 2.0](Runout-LICENSE). Installed unmodified. The CLI witness helper is private and revision-sensitive. The adapter checks the installed Python source digest. CUDA, Warp CPU and NumPy dispatch exist upstream. This release explicitly uses CPU for all four methods and exercises NumPy for a distance parity test. Manifold supplies closed-solid Booleans. No third-party engine code is shipped in the browser. No outbound license change for the host repository.

## Follow-up experiment · angular aliasing

![Gap near zero. The five-degree additions fall below neighboring samples.](results/facets.svg)

The instrument replays the original 10° grid. [A second execution](results/sensitivity.json) adds the half steps without changing the instrument. Reproduce it with `python mechanical/sensitivity.py --out extra`.

| 36-sided meshes | 10° grid minimum | 5° grid minimum | Failing samples at 5° |
|---|---:|---:|---:|
| Centered | 3.985 mm | 3.886 mm | 0 / 72 |
| Eccentric | 0.797 mm | 0.692 mm | 43 / 72 |

The eccentric minimum shifts to ±5° within numerical tolerance. Even the centered polygonal rotor loses almost 0.1 mm at the half step. The original grid always aligns the facets. Halfway through a step, a rotor vertex faces a housing facet, changing the rotor support from 26 cos(π/36) to 26 mm. The script checks each measured gap against the bore apothem minus that support and the largest offset projection on a bore normal. This sampling effect belongs to the polygonal solids. It does not establish a corresponding variation for smooth cylinders or a continuous lower bound.

The same script exercises static separation, two poses, a 512-ray wall sample and blocked withdrawal in both Warp CPU and NumPy on 12-facet inputs. Both agree with independent dimensional checks within the stated script tolerances. The withdrawal probe isolates shaft and retainer. CUDA remains untested.
