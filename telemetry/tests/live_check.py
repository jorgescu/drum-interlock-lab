from pathlib import Path
import tempfile, subprocess, json, time, sys
from datetime import datetime, timezone
from playwright.sync_api import sync_playwright, expect
import argparse

cli = argparse.ArgumentParser(
    description="Exercise the live HTTP and SSE path in Chromium"
)
cli.add_argument("--out", type=Path, required=True)
cli.add_argument("--chromium")
args = cli.parse_args()
args.out.mkdir(parents=True, exist_ok=True)
repo = Path(__file__).resolve().parents[2]
from telemetry.store import Store
from telemetry.model import digest

with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    db = d / "sim.db"
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "telemetry",
            "serve",
            "--case",
            "disconnect",
            "--seed",
            "7",
            "--speed",
            "3",
            "--port",
            "0",
            "--db",
            str(db),
        ],
        cwd=repo,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        url = proc.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:")

        def get(path):
            return json.loads(
                subprocess.check_output(["curl", "--noproxy", "*", "-fsS", url + path])
            )

        meta = get("api/meta")
        assert meta == {"case": "disconnect", "seed": 7, "speed": 3}
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=args.chromium)
            p = browser.new_page()
            problems = []
            p.on("pageerror", lambda e: problems.append(str(e)))
            p.goto(url)
            p.locator("#mode").select_option("live")
            expect(p.locator("#incidents")).to_contain_text("Link stale", timeout=20000)
            expect(p.locator("#incidents")).to_contain_text(
                "Link recovered", timeout=15000
            )
            expect(p.locator("#est")).to_have_text("Agitating", timeout=8000)
            deadline = time.monotonic() + 12
            while True:
                record = get("api/export")
                if record["checkpoint"]["now"] >= 32500:
                    break
                if time.monotonic() > deadline:
                    raise TimeoutError("Receiver run did not finish")
                time.sleep(0.15)
            with p.expect_download() as downloaded:
                p.locator("#export").click()
            assert json.loads(Path(downloaded.value.path()).read_bytes()) == record
            p.locator("#mode").select_option("replay")
            expect(p.locator("#est")).to_have_text("Unknown")
            assert not problems
            browser.close()
        subprocess.run(
            [
                sys.executable,
                "-m",
                "telemetry",
                "backup",
                str(db),
                str(d / "backup.db"),
            ],
            cwd=repo,
            check=True,
        )
        backup = Store(d / "backup.db").export()
        assert all(backup[k] == record[k] for k in backup)
        inputfile = d / "trace.json"
        inputfile.write_text(json.dumps(record))
        h = subprocess.check_output(
            [
                sys.executable,
                "-m",
                "telemetry",
                "verify-log",
                str(inputfile),
                str(d / "rebuilt.db"),
            ],
            cwd=repo,
            text=True,
        ).strip()
        assert h == digest(backup["checkpoint"])
        evidence = {
            "utc": datetime.now(timezone.utc).isoformat(),
            "source": "C plant → loopback HTTP POST → SQLite estimator → SSE → Chromium",
            "curl_meta_http": 200,
            "curl_export_http": 200,
            "seed": meta["seed"],
            "speed": 3,
            "operations": len(record["journal"]),
            "counts": record["checkpoint"]["counts"],
            "incidents": [n for r in record["journal"] for n in r["incidents"]],
            "final_state_sha256": h,
            "restored_backup_matches": True,
            "rebuild_matches": True,
            "browser_export_matches_http": True,
            "js_errors": len(problems),
        }
        assert evidence["counts"]["accepted"] == evidence["counts"]["applied"] == 23
        (args.out / "live-journal.json").write_text(
            json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n"
        )
        (args.out / "live-gateway.json").write_text(
            json.dumps(evidence, indent=2) + "\n"
        )
        print(json.dumps(evidence))
    finally:
        proc.terminate()
        proc.wait(timeout=10)
