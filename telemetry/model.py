"""One-device virtual telemetry contract and event-time estimator. Times are integer milliseconds."""

import hashlib
import json

DEVICE = "drum-01"
WINDOW = 2000
STALE = 5000
FUTURE = 250
PENDING = 64
MAX_TIME = 86_400_000
MEASURES = {
    "tempDc": (0, 1100),
    "rpm": (0, 5000),
    "requests": (0, 31),
    "probeSeq": (0, 100000),
}


def encode(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(x):
    return hashlib.sha256(encode(x).encode()).hexdigest()


def integer(x, low, high):
    return type(x) is int and low <= x <= high


def validate(e):
    keys = {"version", "deviceId", "eventId", "seq", "sensedAt", "measures", "quality"}
    if not isinstance(e, dict) or set(e) != keys:
        raise ValueError("Unexpected event fields")
    if type(e["version"]) is not int or e["version"] != 1 or e["deviceId"] != DEVICE:
        raise ValueError("Unsupported version or device")
    seq = e["seq"]
    if not integer(seq, 0, 100000) or e["eventId"] != f"{DEVICE}:{seq}":
        raise ValueError("Event ID must identify this device and sequence")
    if not integer(e["sensedAt"], 0, MAX_TIME) or e["quality"] not in ("ok", "invalid"):
        raise ValueError("Invalid sample time or quality")
    m = e["measures"]
    if (
        not isinstance(m, dict)
        or set(m) != set(MEASURES)
        or not all(integer(m[k], *v) for k, v in MEASURES.items())
    ):
        raise ValueError("Invalid measurement")
    if m["probeSeq"] > seq:
        raise ValueError("Probe sample cannot be from a future sequence")


def initial():
    return dict(
        now=0,
        watermark=-WINDOW - 1,
        pending=[],
        last=None,
        estimated="Awaiting sample",
        stale=False,
        stuck=False,
        high=-1,
        batch=[],
        burst=False,
        counts={
            k: 0
            for k in (
                "accepted",
                "applied",
                "late",
                "duplicate",
                "reordered",
                "overflow",
                "burst",
            )
        },
        latestDelay=None,
    )


def advance(s, now, event=None, repeat=False):
    """Mutate a private checkpoint. The caller commits state and decisions together."""
    notes = []

    def note(code, detail, seq=None):
        notes.append(dict(at=now, code=code, detail=detail, seq=seq))

    verdict = "clock"
    if event is not None:
        seq = event["seq"]
        stamp = event["sensedAt"]
        lag = now - stamp
        s["latestDelay"] = lag
        if repeat:
            verdict = "duplicate"
            note("DUPLICATE", "Retransmission acknowledged once", seq)
        elif stamp <= s["watermark"] or stamp <= now - WINDOW:
            verdict = "late"
            note("LATE", "Sample crossed the closed event-time boundary", seq)
        elif sum(item[0] > now - WINDOW for item in s["pending"]) >= PENDING:
            verdict = "overflow"
            note("BUFFER_FULL", "Reorder buffer at capacity", seq)
        else:
            verdict = "accepted"
            if stamp < s["high"]:
                s["counts"]["reordered"] += 1
                note("REORDERED", "Earlier sample retained inside the window", seq)
            s["high"] = max(s["high"], stamp)
            s["pending"].append([stamp, seq, now, event["measures"], event["quality"]])
        s["counts"][verdict] += 1
        s["batch"] = [t for t in s["batch"] if now - t <= 100][-7:]
        if not s["batch"]:
            s["burst"] = False
        s["batch"].append(now)
        if len(s["batch"]) >= 4 and not s["burst"]:
            s["burst"] = True
            s["counts"]["burst"] += 1
            note("BURST", "Four or more arrivals within 100 ms", seq)
    if not s["batch"] or now - s["batch"][-1] > 100:
        s["burst"] = False
    s["now"] = now
    s["watermark"] = now - WINDOW
    remaining = []
    for stamp, seq, arr, m, q in sorted(s["pending"], key=lambda a: (a[0], a[1])):
        if stamp > s["watermark"]:
            remaining.append([stamp, seq, arr, m, q])
            continue
        s["last"] = dict(seq=seq, sensedAt=stamp, receivedAt=arr, **m, quality=q)
        s["counts"]["applied"] += 1
        stuck = seq - m["probeSeq"] >= 3
        if stuck != s["stuck"]:
            note(
                "PROBE_STUCK" if stuck else "PROBE_RECOVERED",
                "Probe sample counter is three or more frames behind"
                if stuck
                else "Probe sample counter advancing again",
                seq,
            )
            s["stuck"] = stuck
    s["pending"] = remaining
    last = s["last"]
    stale = now - (last["sensedAt"] if last else 0) >= STALE
    if stale != s["stale"]:
        note(
            "LINK_STALE" if stale else "LINK_RECOVERED",
            "No committed sample younger than five seconds"
            if stale
            else "A timely sample is available",
            last["seq"] if last else None,
        )
        s["stale"] = stale
    if stale:
        s["estimated"] = "Unknown"
    elif last is None:
        s["estimated"] = "Awaiting sample"
    elif last["quality"] != "ok":
        s["estimated"] = "Invalid sample"
    else:
        s["estimated"] = {
            1: "Filling",
            2: "Heating",
            4: "Agitating",
            8: "Draining",
            16: "Spinning",
            0: "Coasting" if last["rpm"] > 5 else "Quiescent",
        }.get(last["requests"], "Unresolved")
    return verdict, notes


def snapshot(s, verdict, notes):
    return dict(
        at=s["now"],
        estimate=s["estimated"],
        sample=s["last"],
        stale=s["stale"],
        stuck=s["stuck"],
        pending=len(s["pending"]),
        watermark=s["watermark"],
        counts=s["counts"].copy(),
        delay=s["latestDelay"],
        verdict=verdict,
        incidents=notes,
    )
