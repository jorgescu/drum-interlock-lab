"""Export an original assembly as OBJ plus a Runout drum/housing manifest."""

import argparse
from pathlib import Path
from geometry import CASES, assembly, encode


def export(case, directory):
    directory.mkdir(exist_ok=False, parents=True)
    for name, mesh in assembly(CASES[case][0]).items():
        with (directory / (name + ".obj")).open("w") as f:
            for v in mesh["v"]:
                print("v", *v, file=f)
            for face in mesh["f"]:
                print("f", *(i + 1 for i in face), file=f)
    if case != "INVALID_GEOMETRY":
        manifest = dict(
            name=case,
            device="cpu",
            parts=["drum.obj", "housing.obj"],
            gates=[dict(type="static", min_clearance_mm=2, all_witnesses=True)],
        )
        (directory / "pair.json").write_bytes(encode(manifest))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("case", choices=CASES)
    p.add_argument("directory", type=Path)
    args = p.parse_args()
    export(args.case, args.directory)
