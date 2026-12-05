"""Loopback-only HTTP gateway. Browser clients receive observations, never actuator operations."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time
from urllib import request
from urllib.parse import urlsplit, parse_qs
from .generator import CASES, DURATION, plant, schedule, truth
from .store import Store, Conflict, Full
from .model import encode, MAX_TIME
from .replay import build, render


class Gateway:
    def __init__(self, path, case, seed, speed):
        if not 0.1 <= speed <= 100 or case not in (*CASES, "manual"):
            raise ValueError("Invalid run settings")
        self.store = Store(path)
        # Bind a persistent session to one provenance and seed even after restart.
        settings = encode(dict(case=case, seed=seed))
        with self.store.connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY, body TEXT)"
            )
            db.execute("INSERT OR IGNORE INTO settings VALUES (1,?)", (settings,))
            if (
                db.execute("SELECT body FROM settings WHERE id=1").fetchone()[0]
                != settings
            ):
                raise Conflict("Existing session has different settings")
        self.case = case
        self.seed = seed
        self.speed = speed
        self.frames = plant(seed) if case != "manual" else []
        self.html = render(build(seed), live=True).encode()
        record = self.store.export()
        self.resume = bool(record["journal"])
        self.base = record["checkpoint"]["now"]
        self.lock = threading.Lock()
        self.started = time.monotonic()
        self.stop = threading.Event()

    def now(self):
        return min(
            MAX_TIME,
            self.base + int((time.monotonic() - self.started) * 1000 * self.speed),
        )

    def write(self, event=None):
        with self.lock:
            return self.store.write(self.now(), event)

    def enrich(self, pairs):
        return [
            dict(
                row, id=i, truth=truth(self.frames, row["at"]) if self.frames else None
            )
            for i, row in pairs
        ]

    def run(self, port):
        self.started = time.monotonic()

        def clock():
            while not self.stop.wait(0.5 / self.speed):
                try:
                    self.write()
                except Full:
                    return
                if self.case != "manual" and self.now() >= DURATION + 500:
                    return

        if self.resume and self.case != "manual":
            return
        threading.Thread(target=clock, daemon=True).start()
        if self.case == "manual":
            return

        def producer():
            url = f"http://127.0.0.1:{port}/api/events"
            for at, event in schedule(self.frames, self.case, self.seed):
                if event is None:
                    continue
                if self.stop.wait(max(0, (at - self.now()) / 1000 / self.speed)):
                    return
                req = request.Request(
                    url,
                    data=encode(event).encode(),
                    headers={"Content-Type": "application/json"},
                )
                with request.urlopen(req, timeout=5) as response:
                    response.read()

        threading.Thread(target=producer, daemon=True).start()


class HTTP(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 32

    def __init__(self, port, gate):
        self.gate = gate
        self.slots = threading.BoundedSemaphore(16)
        super().__init__(("127.0.0.1", port), Handler)

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            try:
                request.sendall(
                    b"HTTP/1.0 503 Service Unavailable\r\nContent-Length: 0\r\n\r\n"
                )
            finally:
                self.shutdown_request(request)
            return
        request.settimeout(4)
        try:
            super().process_request(request, address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def allowed(self):
        port = self.server.server_port
        permitted = {f"localhost:{port}", f"127.0.0.1:{port}"}
        return self.headers.get("Host") in permitted and self.headers.get("Origin") in (
            None,
            *("http://" + host for host in permitted),
        )

    def send_body(self, code, body, media="application/json"):
        raw = body if isinstance(body, bytes) else encode(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", media)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        if not self.allowed():
            return self.send_body(403, {"error": "Origin or host denied"})
        if self.path != "/api/events":
            return self.send_body(404, {"error": "Unknown endpoint"})
        if self.headers.get_content_type() != "application/json":
            return self.send_body(415, {"error": "Expected application/json"})
        if (
            self.headers.get("Transfer-Encoding")
            or len(self.headers.get_all("Content-Length") or []) != 1
        ):
            return self.send_body(400, {"error": "One content length required"})
        try:
            n = int(self.headers["Content-Length"])
            if not 1 <= n <= 2048:
                return self.send_body(413, {"error": "Event size outside bounds"})
            self.connection.settimeout(3)

            def fields(pairs):
                result = dict(pairs)
                if len(result) != len(pairs):
                    raise ValueError("Repeated field")
                return result

            event = json.loads(self.rfile.read(n), object_pairs_hook=fields)
            if not isinstance(event, dict):
                raise ValueError("Expected event object")
            idx, row = self.server.gate.write(event)
            self.send_body(
                200 if row["verdict"] == "duplicate" else 202,
                dict(id=idx, verdict=row["verdict"], receivedAt=row["at"]),
            )
        except Conflict as exc:
            self.send_body(409, {"error": str(exc)})
        except Full as exc:
            self.send_body(429, {"error": str(exc)})
        except (ValueError, TypeError, TimeoutError, RecursionError) as exc:
            self.send_body(400, {"error": str(exc)[:100]})

    def do_GET(self):
        if not self.allowed():
            return self.send_body(403, {"error": "Origin or host denied"})
        g = self.server.gate
        parts = urlsplit(self.path)
        if parts.path == "/":
            return self.send_body(200, g.html, "text/html; charset=utf-8")
        if parts.path == "/api/meta":
            return self.send_body(200, dict(case=g.case, seed=g.seed, speed=g.speed))
        if parts.path == "/api/export":
            return self.send_body(
                200, dict(**g.store.export(), case=g.case, seed=g.seed)
            )
        if parts.path != "/api/stream":
            return self.send_body(404, {"error": "Unknown endpoint"})
        try:
            cursor = int(
                self.headers.get(
                    "Last-Event-ID", parse_qs(parts.query).get("after", ["0"])[0]
                )
            )
            if cursor < 0:
                raise ValueError()
        except ValueError:
            return self.send_body(400, {"error": "Invalid stream cursor"})
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(b"retry: 350\n\n")
            self.wfile.flush()
            # A bounded connection rotates; native EventSource resumes from its last ID.
            for _ in range(12):
                reset, pairs = g.store.feed(cursor)
                if pairs:
                    rows = g.enrich(pairs)
                    cursor = pairs[-1][0]
                    msg = f"id: {cursor}\nevent: {'reset' if reset else 'frames'}\ndata: {encode(rows)}\n\n"
                    self.wfile.write(msg.encode())
                    self.wfile.flush()
                if g.stop.wait(0.15):
                    break
        except (BrokenPipeError, ConnectionResetError):
            pass


def serve(path, port, case, seed, speed):
    g = Gateway(path, case, seed, speed)
    with HTTP(port, g) as http:
        print(f"http://127.0.0.1:{http.server_port}/", flush=True)
        g.run(http.server_port)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            g.stop.set()
