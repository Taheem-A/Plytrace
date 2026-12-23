"""Production bundle, fresh database, actual Stockfish. No external requests."""

import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import expect, sync_playwright

from backend import db
from backend.app import app
from tests.e2e.studio import geometry, gestures, optional_ui, special, variation
from tests.fixtures import FOOL, OTHERS, TACTIC

os.environ["PLYTRACE_OFFLINE"] = "1"


def walkthrough():
    with tempfile.TemporaryDirectory() as tmp:
        db.HOME = Path(tmp)
        db.init()
        with db.db(True) as c:
            c.execute(
                "update settings set value=?",
                (db.Settings(sync=False, threads=1, hash=32).model_dump_json(),),
            )
        server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", log_level="warning", access_log=False)
        )
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{sock.getsockname()[1]}/"
            thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]})
            thread.start()
            try:
                for _ in range(100):
                    if server.started:
                        break
                    time.sleep(0.1)
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(
                        channel=os.getenv("PLYTRACE_BROWSER", "chrome"), headless=True
                    )
                    page = browser.new_page(viewport={"width": 1440, "height": 1000})
                    page.set_default_timeout(9000)
                    errors = []
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.on(
                        "response",
                        lambda r: (
                            errors.append(str(r.status) + " " + r.url) if r.status >= 400 else None
                        ),
                    )

                    def shot(name):
                        page.evaluate("document.fonts.ready")
                        page.evaluate("window.scrollTo(0,0)")
                        page.mouse.move(0, 0)
                        page.wait_for_timeout(200)
                        page.screenshot(
                            path="docs/screenshots/fixture-" + name + ".png",
                            full_page=True,
                            mask=[page.locator("main code")] if name == "engine-settings" else [],
                        )
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name

                    def btn(name):
                        return page.get_by_role("button", name=name, exact=True)

                    def visit(name):
                        page.goto(url + "#" + name)

                    try:
                        page.goto(url)
                        expect(page.get_by_text("Start with a finished game")).to_be_visible()
                        btn("Import PGN").click()
                        area = page.get_by_role("textbox", name="PGN")
                        area.fill("1. e4 *")
                        check = page.get_by_label("I confirm", exact=False)
                        check.check()
                        btn("Import games").click()
                        expect(page.get_by_text("Rejected", exact=False)).to_be_visible()
                        area.fill(f"{TACTIC}\n\n{FOOL}\n\n{OTHERS}")
                        check.check()
                        btn("Import games").click()
                        expect(btn("Review")).to_have_count(4)
                        btn("Review").first.click()
                        expect(page.locator(".square")).to_have_count(64)
                        assert page.locator(".square").first.get_attribute("title").startswith("h1")
                        expect(page.locator(".overview")).to_contain_text("No verified turning point")
                        expect(page.locator(".balance strong")).to_have_text("Not scored")
                        btn("Start").click()
                        page.keyboard.press("ArrowRight")
                        expect(page.locator(".position")).to_contain_text("After 1.e4")
                        btn("Flip board").click()
                        btn("Flip board").click()
                        btn("Analyze game").click()
                        expect(page.locator(".progressText")).to_contain_text("completed", timeout=60000)
                        page.set_viewport_size({"width": 1440, "height": 900})
                        btn("Start").click()
                        expect(page.locator(".overview")).to_contain_text("Turning point")
                        assert page.locator(".signal svg").bounding_box()["width"] > 400
                        geometry(page, btn)
                        gestures(page, btn)
                        shot("overview")
                        btn("Decisions").click()
                        page.locator(".record button", has_text="Nf6").click()
                        expect(page.locator(".event").first).to_contain_text("Allowed forced mate")
                        btn("Moves").click()
                        expect(page.locator(".readout")).to_contain_text(
                            "blocks the route from h5 to f7"
                        )
                        shot("decision")
                        btn("Show why").click()
                        expect(page.locator(".proof[data-path]")).to_have_count(1)
                        page.locator("[data-square=e5]").click(button="right")
                        btn("Clear annotations").click()
                        expect(page.locator("path.proof")).to_have_count(1)
                        btn("Better line").first.click()
                        expect(page.locator(".proof[data-path]")).to_have_attribute("data-path", "g7g6")
                        btn("Forward").click()
                        expect(page.locator(".proof[data-path]")).to_have_attribute("data-path", "g6h5")
                        page.get_by_label("Show evidence").uncheck()
                        expect(page.locator("path.proof")).to_have_count(0)
                        page.get_by_label("Show evidence").check()
                        btn("Played line").click()
                        expect(page.locator(".proof[data-path]")).to_have_attribute("data-path", "g8f6")
                        btn("Forward").click()
                        btn("Forward").click()
                        shot("explanation")
                        expect(btn("Mainline")).to_be_visible()
                        btn("Mainline").click()
                        btn("Guess move").click()
                        expect(page.locator(".compare,.balance,.arrows,.trajectory")).to_have_count(0)
                        btn("Reveal comparison").click()
                        btn("Notes").click()
                        page.get_by_label("Study notes").fill(
                            "Synthetic fixture · check the threat on f7"
                        )
                        btn("Save notes").click()
                        expect(page.get_by_role("alert")).to_contain_text("saved")
                        page.reload()
                        btn("Notes").click()
                        expect(page.get_by_label("Study notes")).to_have_value(
                            "Synthetic fixture · check the threat on f7"
                        )
                        btn("Moves").click()
                        btn("Ply 6").click()
                        btn("Compare before move").click()
                        shot("studio")
                        page.locator("[data-square=g7]").click()
                        page.locator("[data-square=g6]").click()
                        expect(page.locator(".searchState")).to_contain_text("completed", timeout=30000)
                        expect(page.locator(".readout")).to_contain_text("queen on h5")
                        shot("variation")
                        btn("Deep check").click()
                        expect(page.locator(".searchState")).to_contain_text("completed", timeout=30000)
                        expect(page.locator(".searchState")).to_contain_text("1,500,000")
                        btn("Preview").click()
                        variation(page, btn)
                        page.set_viewport_size({"width": 390, "height": 844})
                        shot("compact")
                        page.set_viewport_size({"width": 1024, "height": 820})
                        btn("Toggle theme").click()
                        shot("dark")
                        btn("Toggle theme").click()
                        page.set_viewport_size({"width": 1440, "height": 1000})
                        btn("Notes").click()
                        with page.expect_download() as down:
                            page.get_by_text("Annotated PGN", exact=True).click()
                        assert "Plytrace" in down.value.path().read_text()
                        visit("practice")
                        expect(btn("Reveal solution")).to_be_visible()
                        expect(page.locator(".line,.arrows,.meter")).to_have_count(0)
                        shot("practice")
                        page.locator('[aria-label^="g8 "]').click()
                        page.locator('[aria-label^="f6"]').click()
                        btn("Submit move").click()
                        expect(btn("Retry")).to_be_visible(timeout=30000)
                        btn("Retry").click()
                        btn("Reveal solution").click()
                        expect(page.get_by_text("Solution revealed")).to_be_visible()
                        visit("analytics")
                        page.get_by_label("Rating status").select_option("")
                        expect(page.locator(".metrics")).to_contain_text("4")
                        shot("insights")
                        visit("library")
                        expect(page.locator("tbody tr")).to_have_count(4)
                        shot("library")
                        visit("inbox")
                        expect(page.locator(".latest")).to_be_visible()
                        shot("inbox")

                        visit("settings")
                        page.get_by_label("Default analysis", exact=True).select_option("Quality")
                        page.get_by_label("Interactive variations", exact=True).select_option("Preview")
                        page.get_by_label("Custom nodes", exact=True).fill("10000000")
                        assert not page.get_by_label("Custom refinement cap").evaluate(
                            "e=>e.checkValidity()"
                        )
                        page.get_by_label("Custom refinement cap").fill("50000000")
                        page.get_by_text("Optional local engines", exact=False).click()
                        expect(page.locator("main")).to_contain_text("disabled")
                        btn("Save settings").click()
                        expect(page.get_by_role("alert")).to_contain_text("saved")
                        shot("engine-settings")
                        visit("review/1")
                        expect(page.locator(".progressText")).to_contain_text("Standard completed")
                        before = page.request.get(url + "api/games/1").json()
                        page.get_by_label("Analysis profile").select_option("Quality")
                        btn("Analyze again").click()
                        expect(page.locator(".upgrade")).to_contain_text("running", timeout=16000)
                        expect(page.locator(".overview")).to_contain_text("Turning point")
                        shot("upgrade")
                        btn("Ply 6").click()
                        expect(btn("Quality check")).to_be_visible()
                        expect(btn("Exhaustive check")).to_be_visible()
                        btn("Show why").click()
                        btn("Forward").click()
                        page.locator("[data-square=e5]").click(button="right")
                        btn("Clear annotations").click()
                        btn("Mainline").click()
                        visit("practice")
                        expect(btn("Reveal solution")).to_be_visible()
                        visit("queue")
                        expect(page.locator(".live")).to_contain_text("nodes", timeout=15000)
                        job = page.locator(".job").filter(has_text="Quality").first
                        shot("engine-queue")
                        job.get_by_role("button", name="pause").click()
                        job.get_by_role("button", name="resume").click()
                        job.get_by_role("button", name="cancel").click()
                        expect(job).to_contain_text("canceled")
                        visit("review/1")
                        expect(page.locator(".upgrade")).to_contain_text("canceled")
                        expect(page.locator(".progressText")).to_contain_text("Standard completed")
                        after = page.request.get(url + "api/games/1").json()
                        for key in ("active", "scores", "stats", "notes", "plies", "raw"):
                            assert after[key] == before[key]
                        visit("inbox")

                        optional_ui(page, btn, url, shot)
                        visit("inbox")

                        # UI failure states, with isolated provider and engine responses.
                        def offline(route):
                            result = route.fetch().json()
                            result["engine"] = {"error": "Fixture engine unavailable"}
                            result["sync"]["error"] = "Fixture network unavailable"
                            route.fulfill(json=result)

                        page.route("**/api/status", offline)
                        page.reload()
                        expect(
                            page.get_by_text("Fixture network unavailable", exact=False)
                        ).to_be_visible()
                        page.locator(".latest button").click()
                        expect(btn("Analyze again")).to_be_disabled()
                        btn("End").click()
                        expect(page.locator(".position")).to_contain_text("Qxf7#")
                        special(page, btn, url)
                        assert not errors, errors
                        print("PASS: production browser walkthrough", browser.version)
                    except BaseException:
                        print(page.locator("body").inner_text()[:2000], errors, file=sys.stderr)
                        page.screenshot(path=".local/failure.png", full_page=True)
                        raise
                    finally:
                        browser.close()
            finally:
                server.should_exit = True
                thread.join(15)


if __name__ == "__main__":
    walkthrough()
