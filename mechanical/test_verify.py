"""Analytical support planes and a separate polygon-clipping oracle."""

import hashlib
import json
import math
import os
from pathlib import Path
import unittest

import jsonschema
import numpy as np

import verify as v
from geometry import Design, assembly, CASES, digest, pose


def normals(n):
    return [
        (math.cos(i * math.pi / n), math.sin(i * math.pi / n))
        for i in range(1, n * 2, 2)
    ]


def area(points):
    return (
        abs(
            sum(
                a[0] * b[1] - b[0] * a[1]
                for a, b in zip(points, points[1:] + points[:1])
            )
        )
        / 2
    )


def overlap():
    drum = [
        np.array([5 + 26 * math.cos(math.pi * i / 18), 26 * math.sin(math.pi * i / 18)])
        for i in range(36)
    ]
    clipped = drum
    for normal in normals(36):

        def distance(vertex):
            return vertex @ normal - 30 * math.cos(math.pi / 36)

        output = []
        for a, b in zip(clipped, clipped[1:] + clipped[:1]):
            da, db = distance(a), distance(b)
            if da <= 0:
                output.append(a)
            if da * db < 0:
                output.append(a + (b - a) * (da / (da - db)))
        clipped = output
    return (area(drum) - area(clipped)) * 34


class Verification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = json.loads(
            Path(os.getenv("EVIDENCE", v.ROOT / "evidence.json")).read_text()
        )
        cls.c = {c["id"]: c for c in cls.b["cases"]}

    def test_integrity(self):
        jsonschema.validate(self.b, json.loads((v.ROOT / "schema.json").read_text()))
        self.assertEqual(self.b["engine_source_sha256"], v.source_digest())
        self.assertEqual(list(self.c), list(CASES))
        for path, h in self.b["inputs"].items():
            self.assertEqual(
                hashlib.sha256((v.ROOT / path).read_bytes()).hexdigest(), h
            )
        for k, m in self.b["meshes"].items():
            self.assertEqual(digest(m), k)
        for name, c in self.c.items():
            design, expected, _ = CASES[name]
            self.assertEqual(c["parameters"], v.asdict(design))
            self.assertEqual(c["status"], expected)
            self.assertEqual(
                c["status"], v.aggregate(x["status"] for x in c["checks"].values())
            )
            self.assertEqual(digest(c["models"]), c["geometry_hash"])
            self.assertEqual(
                {k: digest(m) for k, m in assembly(design).items()}, c["models"]
            )
            self.assertEqual(
                "poses" in c["checks"],
                name in ("NOMINAL_ASSEMBLY", "ECCENTRIC_ROTATION"),
            )

    def test_rejection(self):
        c = self.c["INVALID_GEOMETRY"]["checks"]
        self.assertFalse(c["mesh"]["raw"]["drum"])
        self.assertEqual(list(c), ["mesh"])
        for x in (None, math.nan, math.inf, 2 - 1e-7, 2, 2 + 1e-7):
            self.assertEqual(v.classify(x, 2), "UNKNOWN")
        self.assertEqual(v.aggregate([]), "NOT EVALUATED")
        self.assertEqual(v.aggregate(["PASS", "ERROR"]), "ERROR")
        with self.assertRaises(ValueError):
            assembly(Design(band=0))

    def test_measurements(self):
        for c in self.c.values():
            p = Design(**c["parameters"])
            if p.broken:
                continue
            checks = c["checks"]
            for k in ("rear", "front", "gap", "wall"):
                check = checks[k]
                limit = 1 if k in ("rear", "front") else 2
                self.assertEqual(check["required"], limit)
                self.assertAlmostEqual(check["margin"], check["value"] - limit)
                self.assertEqual(
                    check["status"], "PASS" if check["value"] > limit else "FAIL"
                )
                self.assertAlmostEqual(
                    math.dist(*check["witnesses"]), abs(check["value"]), places=5
                )
                if k == "gap" and p.drift == 5:
                    self.assertTrue(check["collision"])
                    self.assertAlmostEqual(
                        check["raw"]["max_overlap_mm3"], overlap(), places=4
                    )
                    self.assertIn(c["intersection"], self.b["meshes"])
                    continue
                d = (
                    p.band
                    if k == "wall"
                    else 4 - p.drift - p.orbit
                    if k == "gap"
                    else 2 - p.shaft
                )
                self.assertAlmostEqual(
                    check["value"], d * math.cos(math.pi / 36), places=5
                )
                if k != "wall":
                    self.assertFalse(check["collision"])
                    self.assertEqual(
                        check["value"], check["raw"]["pairs"][0]["signed_clearance_mm"]
                    )

    def test_angular_resolution(self):
        for name in ["NOMINAL_ASSEMBLY", "ECCENTRIC_ROTATION"]:
            samples = self.c[name]["checks"]["poses"]["samples"]
            p = CASES[name][0]
            for i, s in enumerate(samples):
                a = i * 10
                self.assertEqual(s["angle"], a)
                np.testing.assert_allclose(s["transform"], pose(p, a), atol=1e-10)
                t = math.radians(a)
                x, y = p.drift + p.orbit * math.cos(t), p.orbit * math.sin(t)
                oracle = 4 * math.cos(math.pi / 36) - max(
                    x * u + y * w for u, w in normals(36)
                )
                self.assertAlmostEqual(s["value"], oracle, places=6)
                self.assertEqual(s["value"], s["raw"]["signed_clearance_mm"])
                self.assertEqual(s["status"], "FAIL" if oracle < 2 else "PASS")
                self.assertAlmostEqual(math.dist(*s["witnesses"]), oracle, places=5)
            for stride in [1, 3, 6]:
                sub = samples[::stride]
                print(
                    name,
                    "step",
                    10 * stride,
                    "failed",
                    sum(s["status"] == "FAIL" for s in sub),
                    "of",
                    len(sub),
                )

    def test_withdrawal(self):
        for c in self.c.values():
            if c["parameters"]["broken"]:
                continue
            r = c["checks"]["removal"]
            installed = c["parameters"]["installed"]
            self.assertEqual(r["raw"]["passed"], not installed)
            self.assertEqual(r["status"], "FAIL" if installed else "PASS")
            if installed:
                self.assertEqual(r["raw"]["blocked_by"], "retainer")
                self.assertAlmostEqual(r["first_contact_mm"], 31 - 25, places=4)
                self.assertAlmostEqual(r["raw"]["failure_t_mm"], 32 + 18, places=4)
            else:
                self.assertIsNone(r["first_contact_mm"])

    def test_resolution_and_backends(self):
        for n, backend in [(12, "cpu"), (12, "numpy"), (24, "cpu"), (72, "cpu")]:
            m = assembly(Design(), n)
            a, b = [v.part(k, m[k], backend) for k in ("drum", "housing")]
            d = v.ro.pair_distance_gpu(a, b).min_distance_mm
            self.assertAlmostEqual(d, 4 * math.cos(math.pi / n), places=6)
            print(n, backend, d)

    def test_replay(self):
        for k, args in CASES.items():
            fresh = v.run_case(k, *args, {})
            saved = self.c[k]
            self.assertEqual(fresh["geometry_hash"], saved["geometry_hash"])
            self.assertEqual(fresh["status"], saved["status"])
            self.assertEqual(set(fresh["checks"]), set(saved["checks"]))
            for name, r in fresh["checks"].items():
                old = saved["checks"][name]
                self.assertEqual(r["status"], old["status"])
                if "value" in old:
                    self.assertAlmostEqual(r["value"], old["value"], places=5)
                for x, y in zip(
                    r.get("samples", []), old.get("samples", []), strict=True
                ):
                    self.assertAlmostEqual(x["value"], y["value"], places=5)
                    self.assertEqual(x["status"], y["status"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
