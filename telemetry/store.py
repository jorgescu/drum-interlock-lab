"""A bounded SQLite session. BEGIN IMMEDIATE serializes idempotency, state and journal writes."""

import json
from pathlib import Path
import sqlite3
from .model import (
    encode,
    digest,
    initial,
    advance,
    snapshot,
    validate,
    integer,
    MAX_TIME,
    FUTURE,
)

CAP = 4096
FEED = 128


class Conflict(ValueError):
    pass


class Full(ValueError):
    pass


DDL = """
CREATE TABLE IF NOT EXISTS checkpoint (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS seen (id TEXT PRIMARY KEY, digest TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS journal (id INTEGER PRIMARY KEY, at INTEGER NOT NULL, event TEXT, verdict TEXT NOT NULL, incidents TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS feed (id INTEGER PRIMARY KEY, body TEXT NOT NULL);
"""


class Store:
    def __init__(self, path, cap=CAP):
        self.path = str(path)
        self.cap = cap
        with self.connect() as db:
            if db.execute("PRAGMA user_version").fetchone()[0] not in (0, 1):
                raise ValueError("Unsupported database version")
            db.executescript(DDL)
            db.execute(
                "INSERT OR IGNORE INTO checkpoint VALUES (1,?)", (encode(initial()),)
            )
            db.execute("PRAGMA user_version=1")

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def write(self, at, event=None):
        if not integer(at, 0, MAX_TIME):
            raise ValueError("Invalid reception time")
        if event is not None:
            validate(event)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            s = json.loads(db.execute("SELECT body FROM checkpoint").fetchone()[0])
            if at < s["now"]:
                raise ValueError("Reception time moved backwards")
            repeat = False
            if event is not None:
                if event["sensedAt"] > at + FUTURE:
                    raise ValueError("Device clock exceeds skew bound")
                fingerprint = digest(event)
                old = db.execute(
                    "SELECT digest FROM seen WHERE id=?", (event["eventId"],)
                ).fetchone()
                if old and old[0] != fingerprint:
                    raise Conflict("Event ID has a different payload")
                repeat = bool(old)
            last_id = db.execute("SELECT COALESCE(MAX(id),0) FROM journal").fetchone()[
                0
            ]
            if last_id >= self.cap:
                raise Full(
                    "Session capacity reached. Export and start a fresh session."
                )
            verdict, notes = advance(s, at, event, repeat)
            if event is not None and not repeat:
                db.execute(
                    "INSERT INTO seen VALUES (?,?)", (event["eventId"], fingerprint)
                )
            row = snapshot(s, verdict, notes)
            idx = last_id + 1
            db.execute("UPDATE checkpoint SET body=?", (encode(s),))
            db.execute(
                "INSERT INTO journal VALUES (?,?,?,?,?)",
                (idx, at, encode(event) if event else None, verdict, encode(notes)),
            )
            db.execute("INSERT INTO feed VALUES (?,?)", (idx, encode(row)))
            db.execute("DELETE FROM feed WHERE id<=?", (idx - FEED,))
            return idx, row

    def feed(self, after):
        with self.connect() as db:
            db.execute("BEGIN")
            lo, hi = db.execute("SELECT MIN(id),MAX(id) FROM feed").fetchone()
            reset = lo is not None and (after < lo - 1 or after > hi)
            rows = db.execute(
                "SELECT id,body FROM feed WHERE id>? ORDER BY id",
                (0 if reset else after,),
            ).fetchall()
            return reset, [(i, json.loads(s)) for i, s in rows]

    def export(self):
        with self.connect() as db:
            db.execute("BEGIN")
            state = json.loads(db.execute("SELECT body FROM checkpoint").fetchone()[0])
            log = [
                dict(
                    id=i,
                    at=a,
                    event=json.loads(e) if e else None,
                    verdict=v,
                    incidents=json.loads(n),
                )
                for i, a, e, v, n in db.execute("SELECT * FROM journal ORDER BY id")
            ]
            return dict(version=1, source="simulation", journal=log, checkpoint=state)

    def backup(self, dest):
        # Exclusive destination prevents overwriting an earlier experiment.
        with Path(dest).open("xb"):
            pass
        with self.connect() as src, sqlite3.connect(dest) as target:
            src.backup(target)
