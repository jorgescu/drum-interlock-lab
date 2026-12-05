"""Measure local SQLite transactions and event-time delay separately on a synthetic load."""

import json, platform, sqlite3, time, tempfile, math
from pathlib import Path
from telemetry.store import Store, FEED
from telemetry.model import DEVICE


def percentile(values, f):
    return sorted(values)[math.ceil(len(values) * f) - 1]


def main():
    timings = []
    delays = []
    with tempfile.TemporaryDirectory() as d:
        db = Store(Path(d) / "load.db")
        for seq in range(1200):
            at = seq * 50
            delay = seq % 49
            event = dict(
                version=1,
                deviceId=DEVICE,
                eventId=f"{DEVICE}:{seq}",
                seq=seq,
                sensedAt=at - delay,
                quality="ok",
                measures=dict(tempDc=245, rpm=0, probeSeq=seq, requests=2),
            )
            start = time.perf_counter_ns()
            db.write(at, event)
            timings.append((time.perf_counter_ns() - start) / 1e6)
            delays.append(delay)
        _, row = db.write(63000)
        assert row["counts"]["applied"] == 1200
        assert len(db.feed(0)[1]) == FEED
        sizes = {
            t: db.connect().execute("SELECT COUNT(*) FROM " + t).fetchone()[0]
            for t in ("seen", "journal", "feed")
        }
        bins = [(0, 10), (10, 20), (20, 30), (30, 40), (40, 50)]
        return dict(
            environment=dict(
                os=platform.system(),
                machine=platform.machine(),
                python=platform.python_version(),
                sqlite=sqlite3.sqlite_version,
            ),
            observations=1200,
            virtual_hz=20,
            submit_transaction_ms={
                k: round(percentile(timings, q), 4)
                for k, q in (("p50", 0.5), ("p95", 0.95), ("p99", 0.99))
            },
            simulated_transport_ms={
                f"{lo}..{hi - 1}": sum(lo <= v < hi for v in delays) for lo, hi in bins
            },
            rows_retained=sizes,
        )


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
