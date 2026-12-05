"""Additional CPU/NumPy and half-step checks. The optional output directory defaults to results/."""

import argparse
import json
import math
import numpy as np
from pathlib import Path
from geometry import assembly, Design, pose
from verify import ROOT, REV, benchmark_host, part, ro, classify

parser = argparse.ArgumentParser()
parser.add_argument("--out", type=Path, default=ROOT / "results")
out = parser.parse_args().out
out.mkdir(parents=True, exist_ok=True)
results = dict(revision=REV, host=benchmark_host(), units="mm")
for name in ("cpu", "numpy"):
    meshes = assembly(Design(installed=True), 12)
    pieces = {
        k: part(k, meshes[k], name) for k in ("drum", "housing", "retainer", "shaft")
    }
    drum, housing = pieces["drum"], pieces["housing"]
    s = ro.check_assembly_geometry_gpu(
        {"drum": drum, "housing": housing}, device=name, min_clearance_mm=2
    )
    ps = ro.pair_distance_poses_gpu(
        drum, housing, np.array([pose(Design(), a) for a in [0, 15]])
    )
    wall = ro.check_wall_thickness_gpu(
        housing, device=name, min_wall_mm=2, n_samples=512
    )
    pull = ro.check_removable_gpu(
        {"shaft": pieces["shaft"], "retainer": pieces["retainer"]},
        "shaft",
        [0, 0, -1],
        travel_mm=64,
        device=name,
    )
    results[name] = dict(
        static=s.to_dict(),
        poses=[v.to_dict() for v in ps],
        withdrawal=pull.to_dict(),
        wall=wall.to_dict(),
    )
    assert s.passed and not pull.passed and pull.blocked_by == "retainer"
    assert math.isclose(
        ps[1].min_distance_mm, 30 * math.cos(math.pi / 12) - 26, abs_tol=1e-5
    )
    assert abs(s.min_clearance_mm - 4 * math.cos(math.pi / 12)) < 1e-5
    assert abs(pull.failure_t_mm - 50) < 1e-4
    assert abs(wall.thinnest_measured_mm - 3 * math.cos(math.pi / 12)) < 1e-4
    assert wall.passed and wall.n_valid_hits > 0

for name, p in [("centered", Design()), ("eccentric", Design(drift=1.6, orbit=1.6))]:
    models = assembly(p)
    angles = range(0, 360, 5)
    data = ro.pair_distance_poses_gpu(
        part("drum", models["drum"]),
        part("housing", models["housing"]),
        np.array([pose(p, i) for i in angles]),
    )
    rows = []
    for angle, raw in zip(angles, data, strict=True):
        t = math.radians(angle)
        normals = [math.radians(a) for a in range(5, 360, 10)]
        support = max(
            p.drift * math.cos(a) + p.orbit * math.cos(a - t) for a in normals
        )
        oracle = (
            30 * math.cos(math.pi / 36)
            - 26 * (math.cos(math.pi / 36) if angle % 10 == 0 else 1)
            - support
        )
        assert abs(oracle - raw.min_distance_mm) < 1e-6
        rows.append(
            dict(
                angle_deg=angle,
                raw=raw.to_dict(),
                oracle_mm=oracle,
                status=classify(oracle, 2),
            )
        )
    results[name] = rows
    print(
        name,
        min(r["oracle_mm"] for r in rows),
        sum(r["status"] == "FAIL" for r in rows),
    )
(out / "sensitivity.json").write_text(json.dumps(results, allow_nan=False, indent=2))

# Archive the complete sweep above. Resolve the narrowest sector in the figure.
points = []
for r in results["eccentric"]:
    a = (r["angle_deg"] + 180) % 360 - 180
    if abs(a) > 40:
        continue
    x, y = 330 + a * 6, 190 - 300 * (r["raw"]["min_distance_mm"] - 0.6)
    shape = (
        f'<circle cx="{x}" cy="{y:.3f}" r="5" fill="#ff83ab"/>'
        if a % 10 == 0
        else f'<rect x="{x - 4}" y="{y - 4:.3f}" width="8" height="8" fill="#8fd9cb"/>'
    )
    points.append(shape)
svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 620 245">
<title>Angular aliasing near zero. Added five-degree samples fall below the recorded ten-degree grid.</title>
<rect width="620" height="245" fill="#0d0d0d"/>
<path d="M80 70H580M80 130H580M80 190H580M330 53V197" stroke="#555" stroke-dasharray="3 4"/>
<g font-size="16" font-family="monospace" fill="#d2cfcc">
<text x="27" y="32">Drum gap (mm)</text><text x="27" y="75">1.0</text><text x="27" y="135">0.8</text><text x="27" y="195">0.6</text>
<text x="72" y="221">−40°</text><text x="322" y="221">0°</text><text x="555" y="221">40°</text>
<text x="278" y="32" fill="#ff83ab">● 10° grid</text><text x="416" y="32" fill="#8fd9cb">■ 5° additions</text>
</g>{"".join(points)}</svg>"""
(out / "facets.svg").write_text(svg)
