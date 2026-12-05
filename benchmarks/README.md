# Empirical checks

Compile the C11 controller and plant. Exercise ten scenarios across 16 seeds and four setpoints. An external checker audits heater commands, terminal outputs, and the difference between the stuck level sensor and the modeled reservoir. Time fields use virtual ticks.

From a clean checkout, use the toolchain in the existing CI workflow. Use a new output file for every invocation. The fixture records the default seed and repetition counts.

```sh
python benchmarks/run.py --out measurements.json
```

The JSON contains source revision, workload and fixture digests, raw observations, host timing samples where measured, environment and UTC start. Synthetic inputs are privately supplied or generated for the project. The run makes no distribution grant.
