"""Closed polygonal solids of revolution. Coordinates in mm, axis +Z."""

import hashlib
import json
import math
from dataclasses import dataclass


def encode(data):
    return json.dumps(
        data, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def digest(data):
    return hashlib.sha256(encode(data)).hexdigest()


@dataclass(frozen=True)
class Design:
    drift: float = 0
    orbit: float = 0
    shaft: float = 0
    installed: bool = False
    band: float = 3
    travel: float = 64
    broken: bool = False


CASES = {
    "NOMINAL_ASSEMBLY": (
        Design(),
        "PASS",
        "Concentric surfaces leave room for rotation. The stop ring is parked off axis.",
    ),
    "INSUFFICIENT_CLEARANCE": (
        Design(drift=3),
        "FAIL",
        "A fixed drum offset consumes the clearance reserve before the surfaces touch.",
    ),
    "SHAFT_MISALIGNMENT": (
        Design(shaft=1.6),
        "FAIL",
        "A parallel shaft offset pinches the gap inside both bearing bores.",
    ),
    "ECCENTRIC_ROTATION": (
        Design(drift=1.6, orbit=1.6),
        "FAIL",
        "The drum orbits an off-center datum. At half a turn the two offsets cancel.",
    ),
    "GEOMETRIC_INTERFERENCE": (
        Design(drift=5),
        "FAIL",
        "The drum cuts into the housing. The highlighted solid is their Boolean intersection.",
    ),
    "BLOCKED_DISASSEMBLY": (
        Design(installed=True),
        "FAIL",
        "The installed ring narrows the exit behind the shaft. Both endpoints can be clear while the path is blocked.",
    ),
    "THIN_WALL": (
        Design(band=0.75),
        "FAIL",
        "A recessed central band removes material from the outside. The inside gap stays the same.",
    ),
    "INVALID_GEOMETRY": (
        Design(broken=True),
        "ERROR",
        "One drum triangle is missing. The solid check stops before clearance can be scored.",
    ),
    "SHORT_TRAVEL": (
        Design(installed=True, travel=3),
        "FAIL",
        "Runout extends the requested 3 mm to check withdrawal. The ring blocks the extended path.",
    ),
}


def revolve(profile, n, x=0, y=0):
    """CCW loop in (radius, Z), including axial points for solid end caps."""
    v, f, rings = [], [], []
    for r, z in profile:
        ring = []
        for i in range(n if r else 1):
            a = math.tau * i / n
            ring.append(len(v))
            v.append(
                [round(x + r * math.cos(a), 10), round(y + r * math.sin(a), 10), z]
            )
        rings.append(ring if r else ring * n)
    for a, b in zip(rings, rings[1:] + rings[:1]):
        for i in range(n):
            j = (i + 1) % n
            for tri in ([a[i], a[j], b[j]], [a[i], b[j], b[i]]):
                if len(set(tri)) == 3:
                    f.append(tri)
    return dict(v=v, f=f)


def assembly(p, n=36):
    if n < 8 or not 0 < p.band <= 3 or p.travel <= 0:
        raise ValueError("Invalid mesh resolution, band or travel")

    def ring(inner, outer, lo, hi, x=0, y=0):
        return revolve([(outer, lo), (outer, hi), (inner, hi), (inner, lo)], n, x, y)

    groove = (
        [] if p.band == 3 else [(33, -6), (30 + p.band, -6), (30 + p.band, 6), (33, 6)]
    )
    models = dict(
        drum=ring(22, 26, -17, 17, p.drift + p.orbit),
        housing=revolve([(33, -21), *groove, (33, 21), (30, 21), (30, -21)], n),
        shaft=ring(0, 5, -25, 18, p.shaft),
        rear_bearing=ring(7, 12, -19, -13),
        front_bearing=ring(7, 12, 10, 16),
        retainer=ring(3.5, 8, -32, -31, 0 if p.installed else -22),
        opening=ring(24, 33, 21, 24),
        door=ring(0, 27, 24, 26),
        bezel=ring(27, 31, 24, 27),
    )
    for x in [-1, 1]:
        for y in [-1, 1]:
            models[f"mount_{len(models) - 8}"] = ring(1.6, 3.5, -22, 22, 26 * x, 26 * y)
    if p.broken:
        models["drum"]["f"].pop()
    return models


def pose(p, angle):
    """Rotate around (drift, 0), starting from baked pose zero."""
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    return [
        [c, -s, 0, p.drift * (1 - c)],
        [s, c, 0, -p.drift * s],
        [0, 0, 1, 0],
        [0, 0, 0, 1],
    ]
