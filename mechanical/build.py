"""Embed archived data verbatim for file:// replay and byte-identical export."""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
web = ROOT / "web"


def plots(b):
    a = b["cases"]
    dots = ""
    for i in [0, 3]:
        for row in a[i]["checks"]["poses"]["samples"]:
            x = 50 + 1.5 * row["angle"]
            y = 148 - 30 * row["value"]
            dots += f'<circle cx="{x}" cy="{y}" r="4" fill="{["#8fd9cb", "#ff83ab"][int(i == 3)]}"/>'
    chart = f"""<svg role="img" aria-label="Nominal clearance stays near four millimeters. Eccentric clearance rises from below one to nearly four, then falls again." viewBox="0 0 610 182">
    <path d="M50 88H575" stroke="#ffc19d" stroke-dasharray="5 4"/>{dots}
    <g fill="#d2cfcc" font-size="18" font-family="monospace">
    <text x="14" y="35">4</text><text x="14" y="95">2</text><text x="14" y="155">0</text>
    <text x="48" y="170">0°</text><text x="293" y="170">180°</text><text x="534" y="170">350°</text>
    </g></svg>"""
    sections = ""
    for j, i in enumerate([0, 1, 4]):
        case = a[i]
        ox = 105 + 200 * j
        for name, color in [("housing", "#72869b"), ("drum", "#d8447d")]:
            vertices = b["meshes"][case["models"][name]]["v"]
            path = ""
            for ring in (vertices[:36], vertices[72:108]):
                path += (
                    "M"
                    + "L".join(
                        f"{ox + 2.6 * x:.3f},{99 - 2.6 * y:.3f}" for x, y, _ in ring
                    )
                    + "Z"
                )
            sections += f'<path d="{path}" fill-rule="evenodd" fill="{color}" fill-opacity=".85"/>'
        value = case["checks"]["gap"]["value"]
        sections += f'<text text-anchor="middle" x="{ox}" y="212" fill="#d2cfcc" font-size="18">{value:.3f} mm</text>'
    fig = f'<svg role="img" aria-label="Cross sections of centered, shifted and overlapping drum polygons" viewBox="0 0 610 230">{sections}</svg>'
    return chart, fig


def build(evidence):
    raw = evidence.read_text()
    b = json.loads(raw)
    chart, section = plots(b)
    traces = {
        k: json.loads((ROOT.parent / "fixtures" / f"{k}.json").read_text())
        for k in ["normal", "open_door", "stuck_level"]
    }
    study = (
        (web / "study.html")
        .read_text()
        .replace("@@CHART@@", chart)
        .replace("@@SECTION@@", section)
    )
    values = dict(
        CSS=(web / "style.css").read_text(),
        JS=(web / "app.js").read_text()
        + "\n"
        + (web / "draw.js").read_text()
        + "\ninit()",
        LOGO=(web / "logo.svg").read_text(),
        STUDY=study,
        DATA=raw,
        TRACES=json.dumps(traces, separators=(",", ":")),
    )
    page = (web / "layout.html").read_text()
    for k, value in values.items():
        if k in ("DATA", "TRACES") and "<" in value:
            raise ValueError("Unsafe markup in data")
        page = page.replace("@@" + k + "@@", value)
    if "@@" in page:
        raise ValueError("Unresolved template token")
    return page


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--evidence", type=Path, default=ROOT / "evidence.json")
    p.add_argument("--out", type=Path, default=ROOT / "index.html")
    a = p.parse_args()
    a.out.write_text(build(a.evidence))
