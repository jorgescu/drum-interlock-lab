"""Replayable Runout experiments. Python API, no geometry input from the web."""

import argparse
from dataclasses import asdict
import hashlib
import importlib.metadata as md
import json
import math
from pathlib import Path
import platform
from time import perf_counter

import jsonschema
import manifold3d as mf
import numpy as np
import runout as ro
from runout.cli import _compute_witness_points_fp64

from geometry import CASES, assembly, digest, encode, pose

ROOT = Path(__file__).resolve().parent
REV = "bc1fa5e0d919429add1164e8ed535d0f01096407"
EPS = 1e-6
LIMITS = [
    "Synthetic rigid meshes in mm. Only named checks contribute. No hardware or safety claim.",
    "Static and withdrawal checks start at 0°. Angle samples do not certify intermediate poses.",
    "Penetration depth and wall minima are sampled. A witness may be nonunique.",
    "Independent controller trace. No RPM-to-angle mapping or feedback.",
]


def source_digest():
    directory = Path(ro.__file__).parent
    return digest(
        {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in directory.glob("*.py")
        }
    )


def benchmark_host():
    info = Path("/proc/cpuinfo")
    cpu = (
        next(
            (
                line.split(":")[1].strip()
                for line in info.read_text().splitlines()
                if line.startswith("model name")
            ),
            None,
        )
        if info.exists()
        else platform.processor()
    )
    return dict(
        cpu=cpu,
        os=platform.platform(),
        python=platform.python_version(),
        packages={
            k: md.version(k)
            for k in (
                "warp-lang",
                "numpy",
                "scipy",
                "manifold3d",
                "runout",
                "jsonschema",
            )
        },
    )


def part(key, data, device="cpu", dz=0):
    return ro.GpuBvhPart(
        key,
        np.asarray(data["v"], dtype=np.float64) + [0, 0, dz],
        np.asarray(data["f"], dtype=np.int32),
        device=device,
    )


def classify(value, limit):
    if value is None or not math.isfinite(value) or abs(value - limit) <= EPS:
        return "UNKNOWN"
    return "PASS" if value > limit else "FAIL"


def aggregate(values):
    values = set(values)
    if not values:
        return "NOT EVALUATED"
    for state in ("ERROR", "FAIL", "UNKNOWN", "NOT EVALUATED"):
        if state in values:
            return state
    return "PASS" if values == {"PASS"} else "UNKNOWN"


def gap(a, b, raw, limit, transform=None):
    d = raw["signed_clearance_mm"]
    overlap = raw["overlap_mm3"]
    status = classify(d, limit)
    crossing = bool(
        raw.get("has_strict_crossing")
        or (overlap is not None and overlap > 0)
        or raw["max_penetration_mm"] > 0
    )
    if crossing:
        status = "FAIL"
    points = _compute_witness_points_fp64(
        a,
        b,
        transform_a=None if transform is None else np.array(transform),
        is_penetrating=crossing,
        max_penetration_mm=raw["max_penetration_mm"],
    )
    if any(p is None for p in points):
        raise ValueError("Missing witness")
    if not crossing and not math.isclose(math.dist(*points), d, abs_tol=EPS):
        raise ValueError("Witness length disagrees with distance")
    return dict(
        status=status,
        value=d,
        required=limit,
        margin=d - limit,
        witnesses=list(points),
        collision=crossing,
        pair=[a.name, b.name],
        raw=raw,
    )


def clearance(parts, a, b, limit, device="cpu"):
    raw = ro.check_assembly_geometry_gpu(
        {a: parts[a], b: parts[b]},
        min_clearance_mm=limit,
        device=device,
        contact_tol_mm=1e-6,
        overlap_tol_mm3=1e-6,
    ).to_dict()
    (pair,) = raw["pairs"]
    check = gap(parts[pair["part_a"]], parts[pair["part_b"]], pair, limit)
    if check["status"] == "PASS" and not raw["passed"]:
        check["status"] = "UNKNOWN"
    check["raw"] = raw
    return check


def intersection(models, volume):
    def solid(key):
        m = models[key]
        return mf.Manifold(
            mf.Mesh64(
                np.array(m["v"], dtype=np.float64), np.array(m["f"], dtype=np.uint64)
            )
        )

    clash = solid("housing") ^ solid("drum")
    if not math.isclose(clash.volume(), volume, rel_tol=1e-6):
        raise ValueError("Rendered Boolean disagrees with Runout volume")
    mesh = clash.to_mesh64()
    return dict(v=mesh.vert_properties.tolist(), f=mesh.tri_verts.tolist())


def sweep(parts, p):
    angles = range(0, 360, 10)
    transforms = [pose(p, i) for i in angles]
    a, b = parts["drum"], parts["housing"]
    rows = ro.pair_distance_poses_gpu(a, b, transforms, compute_overlap_volume=True)
    samples = [
        dict(angle=i, transform=t, **gap(a, b, r.to_dict(), 2, t))
        for i, t, r in zip(angles, transforms, rows, strict=True)
    ]
    return dict(status=aggregate(s["status"] for s in samples), samples=samples)


def removal(parts, p, models):
    raw = ro.check_removable_gpu(
        parts, "shaft", (0, 0, -1), travel_mm=p.travel, device="cpu"
    ).to_dict()
    status = (
        "PASS"
        if raw["passed"] and raw["status"] == "pass"
        else ("FAIL" if raw["reason"] == "blocked" else "UNKNOWN")
    )
    check = dict(
        status=status,
        raw=raw,
        first_contact_mm=None,
        reverse=None,
        requested_mm=p.travel,
    )
    if raw["blocked_by"] == "retainer":
        # Runout works inward. Probe ONLY this blocker from the opposite configuration.
        reverse = ro.check_removable_gpu(
            {
                "shaft": part("shaft", models["shaft"], dz=-64),
                "retainer": parts["retainer"],
            },
            "shaft",
            (0, 0, 1),
            travel_mm=64,
            device="cpu",
        ).to_dict()
        if reverse["blocked_by"] != "retainer" or reverse["failure_t_mm"] is None:
            raise ValueError("Reverse query did not locate retainer")
        check.update(reverse=reverse, first_contact_mm=64 - reverse["failure_t_mm"])
    return check


def wall(housing):
    raw = ro.check_wall_thickness_gpu(
        housing, min_wall_mm=2, n_samples=2048, confirm_midpoints=True, device="cpu"
    ).to_dict()
    v = raw["thinnest_measured_mm"]
    s = classify(v, 2)
    if (
        not raw["n_valid_hits"]
        or raw["passed"] is None
        or (s == "PASS" and not raw["passed"])
    ):
        s = "UNKNOWN"
    return dict(
        status=s,
        raw=raw,
        value=v,
        required=2,
        margin=None if v is None else v - 2,
        witnesses=[raw["worst_point_a"], raw["worst_point_b"]],
    )


def run_case(key, p, expected, description, meshes):
    timings = {}

    def timed(k, fn, *args):
        start = perf_counter()
        result = fn(*args)
        timings[k] = 1000 * (perf_counter() - start)
        return result

    models = timed("generate", assembly, p)
    ids = {k: digest(m) for k, m in models.items()}
    meshes.update({ids[k]: m for k, m in models.items()})
    checks = {}
    c = dict(
        id=key,
        expected=expected,
        description=description,
        parameters=asdict(p),
        geometry_hash=digest(ids),
        models=ids,
        checks=checks,
        timings_ms=timings,
        triangles=sum(len(m["f"]) for m in models.values()),
    )

    def load():
        return {k: part(k, m) for k, m in models.items()}

    parts = timed("load", load)
    closed = {k: bool(a.watertight) for k, a in parts.items()}
    valid = all(closed.values())
    checks["mesh"] = dict(status="PASS" if valid else "ERROR", raw=closed)
    if not valid:
        checks["mesh"]["reason"] = (
            "Open surface. Solid verification refused by adapter."
        )
        c["status"] = "ERROR"
        return c
    for label, a, b, limit in [
        ("gap", "drum", "housing", 2),
        ("rear", "shaft", "rear_bearing", 1),
        ("front", "shaft", "front_bearing", 1),
    ]:
        checks[label] = timed(label, clearance, parts, a, b, limit)
    if checks["gap"]["collision"]:
        m = intersection(models, checks["gap"]["raw"]["max_overlap_mm3"])
        c["intersection"] = digest(m)
        meshes[digest(m)] = m
    if key in ("NOMINAL_ASSEMBLY", "ECCENTRIC_ROTATION"):
        checks["poses"] = timed("poses", sweep, parts, p)
    checks["removal"] = timed("removal", removal, parts, p, models)
    checks["wall"] = timed("wall", wall, parts["housing"])
    c["status"] = aggregate(v["status"] for v in checks.values())
    return c


def main(out):
    if (
        md.version("runout") != "0.1.0"
        or source_digest()
        != "08bb00880dfc4bc34de5f79c449d7de366bbad31301768682bd5dcf5773314b2"
    ):
        raise RuntimeError("Runout source does not match pinned revision")
    t = perf_counter()
    bundle = dict(
        schema_version=1,
        source="synthetic_geometry",
        engine="runout",
        revision=REV,
        engine_version=md.version("runout"),
        engine_source_sha256=source_digest(),
        backend="cpu",
        precision="FP64",
        units="mm",
        segments=36,
        guard_mm=EPS,
        limitations=LIMITS,
        host=benchmark_host(),
        cases=[],
        meshes={},
        inputs={
            name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in ("geometry.py", "verify.py", "requirements.txt")
        },
    )
    for k, args in CASES.items():
        c = run_case(k, *args, bundle["meshes"])
        print(
            k, c["status"], {n: x["status"] for n, x in c["checks"].items()}, flush=True
        )
        bundle["cases"].append(c)
    bundle["elapsed_ms"] = (perf_counter() - t) * 1000
    data = encode(bundle)
    jsonschema.validate(bundle, json.loads((ROOT / "schema.json").read_text()))
    out.write_bytes(data)
    print(
        "Evidence",
        len(data),
        "bytes;",
        bundle["elapsed_ms"],
        "ms before validation and encoding",
    )
    if any(c["status"] != c["expected"] for c in bundle["cases"]):
        raise ValueError("Unexpected verdict")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "evidence.json")
    main(parser.parse_args().out)
