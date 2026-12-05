"""Boil the MP-07 C plant down to independent sensor and truth channels."""

from pathlib import Path
from tempfile import TemporaryDirectory
import random
from simulator.run import compile_core, replay, scenario
from .model import DEVICE

CASES = {
    "nominal": "Nominal",
    "disconnect": "Disconnect",
    "stuck": "Stuck probe",
    "burst": "Burst delivery",
    "reorder": "Out of order",
}
DURATION = 32_000
LEVELS = ("brief", "standard", "extended")


def plant(seed):
    if type(seed) is not int or not 0 <= seed <= 65535:
        raise ValueError("Seed must be in [0,65535]")
    with TemporaryDirectory() as d:
        return replay(compile_core(Path(d) / "plant.so"), scenario(0, seed))["frames"][
            :31
        ]


def schedule(frames, case, seed, level="standard"):
    if case not in CASES:
        raise ValueError("Unknown fault")
    if level not in LEVELS:
        raise ValueError("Unknown fault duration")
    i = LEVELS.index(level)
    span = (5, 8, 12)[i]
    batch = (4, 7, 10)[i]
    rng = random.Random(seed)
    actions = []
    for f in frames:
        seq = f["tick"]
        t = 1000 * seq
        lag = rng.randrange(50, 121)
        if case == "disconnect" and 7 <= seq < 7 + span:
            continue
        probe = frames[4] if case == "stuck" and 5 <= seq < 5 + (6, 10, 14)[i] else f
        m = dict(
            tempDc=probe["temp_dc"],
            rpm=f["rpm"],
            requests=f["commands"],
            probeSeq=probe["tick"],
        )
        e = dict(
            version=1,
            deviceId=DEVICE,
            eventId=f"{DEVICE}:{seq}",
            seq=seq,
            sensedAt=t,
            measures=m,
            quality="ok",
        )
        at = t + lag
        if case == "burst" and 6 <= seq < 6 + batch:
            at = (6 + batch) * 1000 + (seq - 6) * 8
        if case == "reorder" and seq == 7:
            at = t + 1550
        if case == "reorder" and seq == 10:
            at = t + (1650, 3300, 4700)[i]
        actions.append((at, e))
        if case == "reorder" and seq == 8:
            actions.append((at + 90, e.copy()))
    actions.extend((t, None) for t in range(0, DURATION + 1, 500))
    return sorted(actions, key=lambda it: (it[0], it[1] is None))


def truth(frames, t):
    f = frames[min(len(frames) - 1, t // 1000)]
    return dict(state=f["state"], tempDc=f["temp_dc"], rpm=f["rpm"], tick=f["tick"])
