"""Execute the full pipeline and preserve both transport input and derived observations."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from .generator import CASES, LEVELS, plant, schedule, truth
from .store import Store
from .model import digest, encode


def run(frames, case, seed, db, level="standard"):
    rows = []
    log = []
    for at, e in schedule(frames, case, seed, level):
        idx, row = db.write(at, e)
        row.update(id=idx, truth=truth(frames, at))
        rows.append(row)
        log.append(dict(receivedAt=at, event=e))
    return dict(
        case=case,
        level=level,
        label=CASES[case],
        seed=seed,
        source="simulation",
        rows=rows,
        transport=log,
        checkpointHash=digest(db.export()["checkpoint"]),
    )


def build(seed=7):
    frames = plant(seed)
    with TemporaryDirectory() as d:
        results = {}
        for case in CASES:
            for level in ("standard",) if case == "nominal" else LEVELS:
                key = case if level == "standard" else case + "-" + level
                results[key] = run(
                    frames, case, seed, Store(Path(d) / (key + ".db")), level
                )
        return results


def render(cases, live=False):
    web = Path(__file__).parent / "web"
    return (
        (web / "template.html")
        .read_text()
        .replace("/*STYLE*/", (web / "style.css").read_text())
        .replace("/*SCRIPT*/", (web / "app.js").read_text())
        .replace("__DATA__", encode(cases).replace("<", "\\u003c"))
        .replace("__LIVE__", "true" if live else "false")
    )


def verify_log(record, dest):
    """Install a verified rebuilt database atomically and never replace an existing file."""
    dest = Path(dest)
    if dest.exists():
        raise FileExistsError(dest)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        path = Path(tmp) / "rebuilt.db"
        store = Store(path)
        if "transport" in record:
            frames = plant(record["seed"])
            for item, expected in zip(record["transport"], record["rows"], strict=True):
                idx, row = store.write(item["receivedAt"], item["event"])
                row.update(id=idx, truth=truth(frames, item["receivedAt"]))
                if row != expected:
                    raise ValueError("Trace output diverged")
            expected_hash = record["checkpointHash"]
        else:
            for entry in record["journal"]:
                idx, row = store.write(entry["at"], entry["event"])
                if (idx, row["verdict"], row["incidents"]) != (
                    entry["id"],
                    entry["verdict"],
                    entry["incidents"],
                ):
                    raise ValueError("Journal decision diverged")
            rebuilt = store.export()
            if any(record[k] != rebuilt[k] for k in rebuilt):
                raise ValueError("Final checkpoint or journal diverged")
            expected_hash = digest(record["checkpoint"])
        actual = digest(store.export()["checkpoint"])
        if actual != expected_hash:
            raise ValueError("Final digest mismatch")
        os.link(path, dest)
        return actual
