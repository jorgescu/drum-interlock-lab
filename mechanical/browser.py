"""Offline CPU-render checks and unaggregated local navigation/redraw timings."""

from pathlib import Path
import json
import os
import time
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parent
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=os.getenv("CHROMIUM"), args=["--disable-gpu"]
    )
    observations = []
    for w in (320, 390, 768, 1024, 1440):
        page = browser.new_page(
            viewport=dict(width=w, height=900),
            has_touch=w <= 768,
            is_mobile=w <= 768,
            offline=True,
        )
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        start = time.perf_counter()
        page.goto((root / "index.html").as_uri())
        page.wait_for_function("ids && ids.some(i=>i>0)")
        ms = 1000 * (time.perf_counter() - start)
        q = page.locator
        assert "SPIN / OK" in q("#controller").inner_text()
        assert "FAIL" == q("#verdict").inner_text()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        timings = page.evaluate(
            """()=>Array.from({length:30},()=>{yaw+=.02;const t=performance.now();draw();return performance.now()-t})"""
        )
        observations.append(dict(width=w, local_first_scene_ms=ms, draw_ms=timings))
        if w <= 768:
            q("#scene").tap()
            q("#scrub").fill("18")
        else:
            q("#angle").fill("18")
        assert q("#verdict").inner_text() == "PASS"
        assert "FAIL" in q("#overall").inner_text()
        q("#trace").select_option("open_door")
        assert "FAULT" in q("#controller").inner_text()
        q("#trace").select_option("stuck_level")
        assert "sensed 0%" in q("#sensors").inner_text()
        for i in range(9):
            q("#case").select_option(str(i))
            assert q("#verdict").inner_text() == (
                "PASS" if i == 0 else "ERROR" if i == 7 else "FAIL"
            )
            if i:
                q("#ab").click()
                assert "PASS" in q("#overall").inner_text()
                q("#ab").click()
            for btn in q("#modes button").all():
                btn.click()
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            q("#reset").click()
            if i in (5, 8):
                q("#end").click()
                assert "6.000" in q("#travelout").inner_text()
            elif i == 7:
                assert "NOT EVALUATED" in q("#overall").inner_text()
            else:
                q("#focus").click()
                q("#limit").fill("11")
                assert "NOT EVALUATED" in q("#rescore").inner_text()
        q("summary").click()
        with page.expect_download() as result:
            q("#export").click()
        assert (
            Path(result.value.path()).read_bytes()
            == (root / "evidence.json").read_bytes()
        )
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert not errors, errors
        page.close()
    print(
        json.dumps(
            dict(
                status="PASS",
                chromium=browser.version,
                method="Headless GPU disabled, DPR 1, file URL. Navigation through automation detecting first part. Synchronous draw calls exclude paint.",
                observations=observations,
            )
        )
    )
