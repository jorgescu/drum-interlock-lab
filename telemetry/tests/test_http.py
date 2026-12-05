import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from telemetry.server import Gateway, HTTP
from telemetry.model import DEVICE
from telemetry.store import FEED


class HTTPContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.g = Gateway(Path(cls.tmp.name) / "http.db", "manual", 7, 1)
        cls.http = HTTP(0, cls.g)
        cls.port = cls.http.server_port
        cls.worker = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.worker.start()

    @classmethod
    def tearDownClass(cls):
        cls.g.stop.set()
        cls.http.shutdown()
        cls.http.server_close()
        cls.worker.join()
        cls.tmp.cleanup()

    def call(self, method, path, body=None, headers=None):
        h = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        h.request(method, path, body=body, headers=headers or {})
        r = h.getresponse()
        data = r.read().decode()
        h.close()
        return r.status, data

    def test_api_receipt_and_retransmission(self):
        stamp = self.g.now()
        e = {
            "version": 1,
            "deviceId": DEVICE,
            "eventId": DEVICE + ":7",
            "seq": 7,
            "sensedAt": stamp,
            "quality": "ok",
            "measures": {"tempDc": 200, "rpm": 10, "requests": 4, "probeSeq": 7},
        }
        hdr = {"Content-Type": "application/json"}
        code, r = self.call("POST", "/api/events", json.dumps(e), hdr)
        self.assertEqual(code, 202)
        self.assertGreaterEqual(json.loads(r)["receivedAt"], stamp)
        self.assertEqual(self.call("POST", "/api/events", json.dumps(e), hdr)[0], 200)
        self.assertEqual(
            self.call(
                "POST", "/api/events", json.dumps({**e, "quality": "invalid"}), hdr
            )[0],
            409,
        )
        self.assertEqual(self.call("GET", "/api/export")[0], 200)

    def test_bad_envelopes_and_routes(self):
        for body, headers, code in [
            (b"{}", {}, 415),
            (b"[]", {"Content-Type": "application/json"}, 400),
            (
                b"{}",
                {
                    "Content-Type": "application/json",
                    "Origin": "https://unrelated.invalid",
                },
                403,
            ),
            (b"x" * 2049, {"Content-Type": "application/json"}, 413),
            (b'{"version":1,"version":1}', {"Content-Type": "application/json"}, 400),
        ]:
            self.assertEqual(self.call("POST", "/api/events", body, headers)[0], code)
        self.assertEqual(self.call("GET", "/api/stream?after=-1")[0], 400)
        self.assertEqual(
            self.call("GET", "/api/meta", headers={"Host": "example.invalid"})[0], 403
        )
        self.assertEqual(self.call("POST", "/api/commands", "{}")[0], 404)

    def test_sse_resume_and_expired_cursor(self):
        for _ in range(FEED + 3):
            self.g.write()
        latest = self.g.store.feed(0)[1][-1][0]
        code, body = self.call(
            "GET", "/api/stream", headers={"Last-Event-ID": str(latest - 1)}
        )
        self.assertEqual(code, 200)
        self.assertIn("event: frames", body)
        batch = json.loads(
            next(l[6:] for l in body.splitlines() if l.startswith("data: "))
        )
        self.assertEqual([r["id"] for r in batch], [latest])
        self.assertIn(
            "event: reset",
            self.call("GET", "/api/stream", headers={"Last-Event-ID": "1"})[1],
        )

    def test_unknown_truth_manual(self):
        self.assertIsNone(self.g.enrich([(1, {"at": 0})])[0]["truth"])
