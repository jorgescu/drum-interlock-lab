# Clock, delivery and replay contract

A session represents one virtual drum. Integers are milliseconds since its origin. The [observation schema](../schemas/device-event.schema.json) covers the producer record. The [arrival schema](../schemas/arrival.schema.json) adds the trusted receipt time; a null observation advances only the clock. Numeric temperature uses tenths of a degree Celsius. RPM uses revolutions per minute. The five request bits come from the simulated controller. The probe sample counter tracks the temperature sensor independently.

| Field or condition | Receiver action |
| --- | --- |
| Stable `deviceId:seq` | Store the normalized input digest. Identical retries can create diagnostic journal entries but can apply the measurement only once. Changed payload, same ID returns HTTP 409. |
| `sensedAt` | Device sample time. The gateway assigns `receivedAt` from its monotonic session clock. Samples more than 250 ms in the future are rejected. Negative transport delays within that bound represent allowed clock skew. |
| `receivedAt − 2,000 ms` | Inclusive closed watermark. First arrivals at or behind this boundary are late. Buffered events reaching the watermark commit in order of sensor time, then sequence. |
| Age ≥ 5,000 ms | An independent receiver tick marks the estimate unknown. Fresh committed evidence clears this incident. Diagnostic retries cannot refresh a sensor. |
| `seq − probeSeq ≥ 3` | Record a stuck-probe incident on the first affected committed sample. A new counter clears it. An unchanged physical temperature alone is insufficient. |
| Four deliveries in 100 ms | Open a burst incident. A quiet interval rearms the rule. Delivery attempts include retransmissions. |
| Limits | 64 pending entries, 128 retained SSE snapshots and 4,096 committed receipt/clock operations per session. Overflow is a terminal diagnostic drop for that ID. A full session rejects further writes with HTTP 429. |

`POST /api/events` accepts a JSON observation of up to 2,048 bytes. HTTP 202 acknowledges a recorded attempt (inspect the verdict); 200 acknowledges a duplicate. `GET /api/meta` identifies seed, case and clock speed. `GET /api/export` obtains a transactionally consistent journal and checkpoint. `GET /api/stream` sends JSON batches with committed cursor IDs. On reconnect the server honors Last-Event-ID and sends the retained tail as a reset when the cursor has expired. After a reset, lifetime counters still cover the whole session; the visible incident list covers the retained window. Every original input remains available in the bounded export.

The database advertises schema version 1. Back up into a new filename before migration and preserve that copy. Future unknown versions are rejected. To roll back, run the original tagged code with the backup. The CLI can independently replay an exported journal or an offline trace into a new file, verify decisions and the final checkpoint, then install the verified database. A live export does not depend on repeating the original wall-clock timings. [SQLite backup documentation](https://www.sqlite.org/backup.html) · [Server-sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html)
