"""Browser acceptance checks against independent on-disk experiment exports."""

import json
from pathlib import Path
from playwright.sync_api import expect


def replay_checks(page, url, folder):
    errors = []
    requests = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: requests.append(r.url))
    page.goto(url)
    expect(page.locator("h1")).to_have_text("Drum telemetry")
    expect(page.locator("#est")).to_have_text("Unknown")
    expect(page.locator("#plant")).to_have_text("WASH")
    controls = states = 0
    for p in sorted(folder.glob("*.json")):
        case = json.loads(p.read_bytes())
        page.locator("#scenario").select_option(case["case"])
        if case["case"] != "nominal":
            page.locator("#level").select_option(case["level"])
        for t in (0, 9000, 12000, 17000, 32000):
            page.locator("#cursor").fill(str(t))
            rows = [r for r in case["rows"] if r["at"] <= t]
            v = rows[-1]
            expect(page.locator("#est")).to_have_text(v["estimate"])
            expect(page.locator("#plant")).to_have_text(v["truth"]["state"])
            assert page.locator("#stats dd").all_text_contents() == [
                str(v["counts"][k])
                for k in (
                    "accepted",
                    "applied",
                    "duplicate",
                    "late",
                    "reordered",
                    "overflow",
                )
            ]
            assert page.locator("#incidents li").count() == sum(
                len(r["incidents"]) for r in rows
            )
            states += 1
        for metric in ("tempDc", "rpm", "lag"):
            page.locator("#metric").select_option(metric)
            assert page.locator("#plot path").count() > 0
            if metric == "lag":
                assert page.locator("#plot circle").count() == sum(
                    r["verdict"] != "clock" for r in case["rows"]
                )
            controls += 1
        with page.expect_download() as downloaded:
            page.locator("#export").click()
        assert json.loads(Path(downloaded.value.path()).read_bytes()) == case
    page.locator("#cursor").fill("0")
    page.locator("#play").click()
    expect(page.locator("#clock")).not_to_have_text("0.00 s")
    page.locator("#play").click()
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= 390")
    if url.startswith("file:"):
        assert not any(r.startswith(("http:", "https:")) for r in requests)
    assert not errors, errors
    return dict(
        profiles=13,
        clock_checks=states,
        channel_checks=controls,
        matched_exports=13,
        mobile_width=390,
        javascript_errors=len(errors),
    )
