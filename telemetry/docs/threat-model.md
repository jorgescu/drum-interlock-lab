# Local gateway trust boundary

The local HTTP demo binds only to 127.0.0.1. It checks the Host and browser Origin on requests, accepts allowlisted observation fields and bounded integer values, and rejects remote clock assignments, arbitrary device identities, oversized bodies and repeated JSON keys. Writes require JSON and a single declared body length. The listener limits concurrent handlers to 16. The estimator has no control route, GPIO, MQTT, serial, broker or hardware connection. All displays describe a simulated run.

Loopback is a trust assumption. Another process running on the same host can fabricate valid synthetic samples. An event ID prevents repeat application but does not authenticate a device. Device authentication, TLS, tenant isolation, quotas across sessions, clock synchronization and field calibration require separate engineering before any external ingestion. Only the owner-private static replay is hosted.

The historical course firmware is team work. The upstream commit and serial-reader attribution are documented in the MP-07 handoff. This module uses the independently implemented simulator. Its generated identifiers and measurements carry no personal or customer data. No additional public redistribution license is assigned by this phase.
