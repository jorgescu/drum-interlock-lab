# Architecture and integration decision

**Decision.** Extend the original MP-07 Drum Interlock Lab under `telemetry/`. Its independent C11 simulator at commit `dce68d8b40cfa1bcff57afd54a839fa42292ddbf` already defines seeded plant dynamics, nominal phases and onboard faults. This module owns the transport boundary and the receiver's knowledge of the plant. A standalone repository would still require the same generator, units, clock and state definitions.

The scenario compiler calls the original C ABI through [the MP-07 runner](../../simulator/run.py). It builds a truth timeline for the observer and a separate transport schedule for the receiver. Simulated sensor and actuator-request observations cross the transport. Ground-truth controller state reaches only the comparison view. FILLING, HEATING and SPIN have distinguishable request bits. WASH and RINSE both request agitation. A receiver must display Agitating in both cases. When all requests are zero, residual motion distinguishes Coasting from Quiescent. A lost link leaves the last observation in the ledger and changes the displayed estimate to Unknown.

During replay, the scheduled receiver clock is exact. During live operation the generator performs real loopback POSTs, the host monotonic clock stamps each reception, and an independent timer advances the estimator while the link is silent. SQLite commits the deduplication decision, input, checkpoint and feed row in one transaction. The SSE route serves committed snapshots. The same browser code reads the served snapshots or a portable trace. Live reaction times include host scheduling jitter.

MP-11 contributes the principle of binding an idempotency key to normalized input. Device event IDs embed the device and sequence; retransmission with changed content is a conflict. MP-11 job attempts, leases, workers and database schemas have no role in this module.

HTTP keeps the path observable with curl and a browser. Standard-library SQLite provides a bounded single-session journal. The packaged deployment is an owner-private static replay. A broker, a hosted database and a public submission endpoint would add no evidence for these four experiments.
