import argparse, json
from tempfile import TemporaryDirectory
from pathlib import Path
from .generator import CASES
from .replay import build, render, verify_log
from .server import serve
from .store import Store


def main():
    cli = argparse.ArgumentParser(description="Drum Interlock telemetry simulator")
    sub = cli.add_subparsers(dest="action", required=True)
    p = sub.add_parser("replay")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("serve")
    p.add_argument("--db", type=Path, required=True)
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--case", choices=[*CASES, "manual"], default="disconnect")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--speed", type=float, default=1)
    for name in ("backup", "verify-log"):
        p = sub.add_parser(name)
        p.add_argument("source", type=Path)
        p.add_argument("destination", type=Path)
    args = cli.parse_args()
    if args.action == "serve":
        return serve(args.db, args.port, args.case, args.seed, args.speed)
    if args.action == "backup":
        if not args.source.is_file():
            cli.error("Source database missing")
        return Store(args.source).backup(args.destination)
    if args.action == "verify-log":
        rec = json.loads(args.source.read_bytes())
        print(verify_log(rec, args.destination))
        return
    cases = build(args.seed)
    contents = {"index.html": render(cases)}
    for key, case in cases.items():
        contents[key + ".json"] = (
            json.dumps(case, sort_keys=True, separators=(",", ":")) + "\n"
        )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.out.parent) as tmp:
        stage = Path(tmp) / "run"
        stage.mkdir()
        for name, value in contents.items():
            (stage / name).write_text(value)
        try:
            stage.rename(args.out)
        except OSError:
            if not args.out.is_dir() or set(contents) != {
                p.name for p in args.out.iterdir()
            }:
                cli.error("Output directory already contains a different experiment")
            if any(
                (args.out / k).read_bytes() != (stage / k).read_bytes()
                for k in contents
            ):
                cli.error("Existing output differs; select a new destination")
    print(args.out)


if __name__ == "__main__":
    main()
