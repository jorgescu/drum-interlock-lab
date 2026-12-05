from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sqlite3
import unittest
from telemetry.model import PENDING
from telemetry.store import Store, Conflict, Full, FEED
from telemetry.generator import plant
from telemetry.replay import build, verify_log


def event(seq, stamp=None):
    return {
        "version": 1,
        "deviceId": "drum-01",
        "eventId": f"drum-01:{seq}",
        "seq": seq,
        "sensedAt": seq * 1000 if stamp is None else stamp,
        "quality": "ok",
        "measures": {"tempDc": 220, "rpm": 0, "requests": 2, "probeSeq": seq},
    }


class Contracts(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Path(self.tmp.name)
        self.db = Store(self.p / "base.db")

    def test_exactly_once_and_conflict_roll_back(self):
        db = self.db
        e = event(0)
        self.assertEqual(db.write(0, e)[1]["verdict"], "accepted")
        self.assertEqual(db.write(10, e)[1]["verdict"], "duplicate")
        before = db.export()
        with self.assertRaises(Conflict):
            db.write(11, {**e, "quality": "invalid"})
        self.assertEqual(db.export(), before)
        _, row = db.write(2000)
        self.assertEqual((row["counts"]["applied"], row["sample"]["seq"]), (1, 0))

    def test_malformed_contract(self):
        for changes in (
            {"seq": True},
            {"deviceId": "other"},
            {"receivedAt": 10},
            {"eventId": "drum-01:99"},
            {"quality": None},
            {"version": True},
            {"sensedAt": -1},
            {"measures": {}},
            {"measures": {**event(0)["measures"], "probeSeq": 1}},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.db.write(0, {**event(0), **changes})
        self.assertFalse(self.db.export()["journal"])

    def test_clock_and_exact_boundaries(self):
        self.db.write(0, event(0, 250))
        with self.assertRaises(ValueError):
            self.db.write(0, event(1, 251))
        self.assertEqual(self.db.write(2250)[1]["sample"]["seq"], 0)
        self.assertEqual(self.db.write(2250, event(1, 250))[1]["verdict"], "late")
        with self.assertRaises(ValueError):
            self.db.write(2249)

    def test_stale_clock_without_messages(self):
        self.db.write(0, event(0))
        self.db.write(2000)
        self.assertFalse(self.db.write(4999)[1]["stale"])
        idx, row = self.db.write(5000)
        self.assertEqual(row["estimate"], "Unknown")
        self.assertEqual([x["code"] for x in row["incidents"]], ["LINK_STALE"])
        self.assertFalse(self.db.write(5100)[1]["incidents"])
        self.db.write(5200, event(1, 5200))
        self.assertEqual(
            self.db.write(7200)[1]["incidents"][0]["code"], "LINK_RECOVERED"
        )

    def test_buffer_order_ties_and_expiry(self):
        d = self.db
        d.write(500, event(5, 500))
        d.write(510, event(2, 450))
        d.write(512, event(7, 500))
        row = d.write(2500)[1]
        self.assertEqual(
            (
                row["sample"]["seq"],
                row["counts"]["applied"],
                row["counts"]["reordered"],
            ),
            (7, 3, 1),
        )
        self.assertEqual(d.write(3000, event(8, 10))[1]["verdict"], "late")
        self.assertEqual(d.write(3300)[1]["sample"]["seq"], 7)

    def test_capacity_restart_backup_replay(self):
        limited = Store(self.p / "cap.db", cap=3)
        limited.write(0, event(0))
        limited.write(1, event(0))
        limited.write(2000)
        before = limited.export()
        with self.assertRaises(Full):
            limited.write(2100, event(1))
        self.assertEqual(before, limited.export())
        limited.backup(self.p / "copy.db")
        self.assertEqual(Store(self.p / "copy.db").export(), before)
        with self.assertRaises(FileExistsError):
            limited.backup(self.p / "copy.db")
        verify_log(before, self.p / "replay.db")
        self.assertEqual(Store(self.p / "replay.db").export(), before)

    def test_concurrent_duplicates(self):
        with ThreadPoolExecutor(max_workers=8) as jobs:
            values = list(
                jobs.map(lambda _: self.db.write(0, event(0))[1]["verdict"], range(24))
            )
        self.assertEqual(values.count("accepted"), 1)
        self.assertEqual(values.count("duplicate"), 23)

    def test_buffer_and_feed_retention(self):
        for i in range(PENDING):
            self.db.write(0, event(i, 0))
        self.assertEqual(self.db.write(0, event(PENDING, 0))[1]["verdict"], "overflow")
        self.assertEqual(
            self.db.write(2000, event(PENDING + 1, 2000))[1]["verdict"], "accepted"
        )
        for t in range(FEED + 2):
            self.db.write(2000 + t)
        reset, rows = self.db.feed(0)
        self.assertTrue(reset)
        self.assertEqual(len(rows), FEED)
        self.assertEqual(self.db.feed(rows[-1][0]), (False, []))
        self.assertEqual(self.db.feed(rows[-2][0])[1][0][0], rows[-1][0])

    def test_schema_version(self):
        with sqlite3.connect(self.db.path) as db:
            db.execute("PRAGMA user_version=9")
        with self.assertRaises(ValueError):
            Store(self.db.path)


class Simulation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = build(7)

    def test_reference_c_plant(self):
        canonical = json.loads(
            (Path(__file__).resolve().parents[2] / "fixtures/normal.json").read_bytes()
        )["frames"]
        self.assertEqual(plant(7), canonical[:31])
        self.assertNotEqual(plant(8), plant(7))

    def test_all_profiles_reproduce(self):
        self.assertEqual(self.cases, build(7))
        self.assertEqual(len(self.cases), 13)

    def test_deterministic_failure_causes(self):
        expected = {
            "disconnect": {"LINK_STALE", "LINK_RECOVERED"},
            "stuck": {"PROBE_STUCK", "PROBE_RECOVERED"},
            "burst": {"BURST", "LATE"},
            "reorder": {"REORDERED", "DUPLICATE", "LATE"},
        }
        for name, codes in expected.items():
            rows = self.cases[name]["rows"]
            observed = {n["code"] for row in rows for n in row["incidents"]}
            self.assertTrue(codes <= observed)
        self.assertFalse(any(row["incidents"] for row in self.cases["nominal"]["rows"]))
        for key in ("disconnect", "stuck", "burst", "reorder"):
            brief = [
                (n["at"], n["code"])
                for r in self.cases[key + "-brief"]["rows"]
                for n in r["incidents"]
            ]
            extended = [
                (n["at"], n["code"])
                for r in self.cases[key + "-extended"]["rows"]
                for n in r["incidents"]
            ]
            self.assertNotEqual(brief, extended)

    def test_plant_truth_is_independent(self):
        by_clock = lambda case: {
            r["at"]: r["truth"] for r in case["rows"] if r["verdict"] == "clock"
        }
        truths = by_clock(self.cases["nominal"])
        for c in self.cases.values():
            self.assertEqual(by_clock(c), truths)
        row = next(r for r in self.cases["disconnect"]["rows"] if r["at"] == 12000)
        self.assertEqual((row["truth"]["state"], row["estimate"]), ("WASH", "Unknown"))
        self.assertTrue(
            all(
                "truth" not in v["event"]
                for v in self.cases["nominal"]["transport"]
                if v["event"]
            )
        )


class PortableTrace(unittest.TestCase):
    def test_import_and_failed_import_are_atomic(self):
        with TemporaryDirectory() as d:
            base = Path(d)
            data = build(7)["reorder"]
            self.assertEqual(
                verify_log(data, base / "restored.db"), data["checkpointHash"]
            )
            data["rows"][5]["estimate"] = "incorrect"
            with self.assertRaises(ValueError):
                verify_log(data, base / "invalid.db")
            self.assertFalse((base / "invalid.db").exists())
            with self.assertRaises(FileExistsError):
                verify_log(data, base / "restored.db")
