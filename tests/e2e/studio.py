"""Browser invariants run only with the standalone temporary walkthrough database."""

from playwright.sync_api import expect


def geometry(page, btn):
    expect(page.locator(".match")).to_contain_text("1020")
    expect(page.locator(".match")).to_contain_text("1000")
    expect(page.locator(".players")).to_contain_text("Insufficient evidence")
    expect(btn("black Blunder 1")).to_be_enabled()
    for width, height in [(1920, 1080), (1280, 720), (1366, 768), (1440, 900)]:
        page.set_viewport_size({"width": width, "height": height})
        assert page.evaluate("""()=>{
        const [board,record,readout,graph]=['.board','.record','.readout','.signal svg'].map(s=>document.querySelector(s).getBoundingClientRect())
        return board.width===board.height && board.right<record.left && record.right<readout.left &&
        graph.width>board.width*.85 && graph.height>40 && graph.bottom<innerHeight &&
        document.documentElement.scrollHeight<=innerHeight && document.documentElement.scrollWidth<=innerWidth
        }""")
        expect(page.locator(".swing")).to_be_in_viewport(ratio=0.99)
    btn("Breakdown").click()
    expect(page.locator(".parts")).to_contain_text("Strategy")
    expect(page.locator(".parts")).to_contain_text("Insufficient evidence")
    btn("Move types").click()
    btn("black Blunder 1").click()
    expect(btn("Ply 6")).to_have_attribute("aria-current", "step")
    btn("Moves").click()
    chart = page.locator(".signal")
    bounds = chart.bounding_box()
    chart.hover(position={"x": bounds["width"] * 6 / 7, "y": 10})
    expect(page.locator(".chartTitle")).to_contain_text("White +M1")
    chart.click(position={"x": bounds["width"] * 5 / 7, "y": 10})
    expect(btn("Ply 5")).to_have_attribute("aria-current", "step")
    chart.press("ArrowRight")
    expect(btn("Ply 6")).to_have_attribute("aria-current", "step")
    expect(page.locator(".balance strong")).to_have_text("White +M1")
    btn("Flip board").click()
    expect(page.locator(".balance strong")).to_have_text("White +M1")
    btn("Flip board").click()
    btn("Start").click()


def gestures(page, btn):
    def square(name):
        return page.locator("[data-square=" + name + "]")

    def center(s):
        b = square(s).bounding_box()
        return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2

    def drag(a, b, via=None, button="right"):
        page.mouse.move(*center(a))
        page.mouse.down(button=button)
        if via:
            page.mouse.move(*center(via), steps=5)
        page.mouse.move(*(center(b) if b else (5, 5)), steps=6)
        if b and button == "right":
            expect(page.locator("g[opacity] [data-path]")).to_have_count(1)
        page.mouse.up(button=button)

    assert not square("a1").evaluate(
        "el=>el.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true}))"
    )
    square("a1").click(button="right")
    expect(page.locator(".paint")).to_have_count(1)
    square("a1").click(button="right")
    expect(page.locator(".paint")).to_have_count(0)
    path = page.locator("path.manual")
    drag("a1", "a5")
    assert path.get_attribute("d").count("L") == 1
    drag("a5", "a1")
    expect(path).to_have_count(0)
    drag("g1", "f3", "f1")
    one = path.get_attribute("d")
    assert one.count("L") == 2
    drag("f3", "g1", "f1")
    expect(path).to_have_count(0)
    drag("g1", "f3", "g3")
    assert path.get_attribute("d") != one
    square("b1").click()
    expect(path).to_have_count(0)
    page.mouse.move(*center("a1"))
    page.mouse.down(button="right")
    page.mouse.move(*center("a3"))
    page.locator(".interactive").dispatch_event("pointercancel", {"pointerId": 1})
    page.mouse.up(button="right")
    expect(path).to_have_count(0)
    drag("a1", None)
    expect(path).to_have_count(0)
    drag("a2", None, button="left")
    expect(page.locator(".position")).to_contain_text("Starting")
    btn("Flip board").click()
    drag("b1", "c3")
    expect(path).to_have_attribute("data-path", "b1c3")
    btn("Clear annotations").click()
    expect(path).to_have_count(0)
    btn("Annotation mode").click()
    drag("e2", "e4", button="left")
    expect(btn("Ply 1")).to_have_attribute("aria-current", "step")
    btn("Flip board").click()
    btn("Start").click()


def variation(page, btn):
    page.locator("[data-square=h5]").click()
    page.locator("[data-square=f3]").click()
    expect(page.locator(".crumbs")).to_contain_text("Qf3")
    btn("Back").click()
    expect(page.locator(".readout h2:visible")).to_have_text("3... g6")
    expect(page.locator(".searchState")).to_contain_text("cached", timeout=15000)
    held = []
    page.route("**/api/focus/*", lambda route: held.append(route), times=1)
    btn("Forward").click()
    expect(page.locator(".searchState")).to_contain_text("Preview")
    for _ in range(150):
        if held:
            break
        page.wait_for_timeout(50)
    assert held
    btn("Return to game").click()
    expect(btn("Ply 6")).to_have_attribute("aria-current", "step")
    expect(page.locator(".position")).to_contain_text("After 3.Qh5")
    expect(page.locator(".record button")).to_have_count(7)
    expect(page.locator(".crumbs")).to_have_count(0)
    btn("After move").click()
    # Deliberately release the old branch response only after returning.
    held[0].continue_()
    page.wait_for_timeout(650)
    expect(page.locator(".searchState")).to_have_count(0)
    expect(page.locator(".balance strong")).to_have_text("White +M1")


def special(page, btn, url):
    page.unroute("**/api/status")

    def show(fen, moves):
        pgn = f'[White "Test"]\n[Black "Second"]\n[SetUp "1"]\n[FEN "{fen}"]\n[Result "1-0"]\n\n1. {moves} 1-0'
        d = page.request.post(
            url + "api/import",
            headers={"X-Plytrace": "1"},
            data={"text": pgn, "finished": True, "study": True},
        ).json()[0]
        assert "id" in d, d
        page.goto(url + "#review/" + str(d["id"]))
        expect(page.locator(".match")).to_contain_text("Second")
        expect(page.locator(".position")).to_contain_text("Starting")
        page.wait_for_timeout(170)

    page.evaluate("""()=>{window.slides=[]; const orig=Element.prototype.animate;
    Element.prototype.animate=function(...args){ if(this.classList.contains("piece"))window.slides.push(this.parentElement.dataset.square);return orig.apply(this,args)}}""")
    show("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "O-O")
    btn("Next").click()
    assert page.evaluate("slides") == ["g1", "f1"]
    page.wait_for_timeout(170)
    btn("Previous").click()
    assert page.evaluate("slides.slice(-2)") == ["e1", "h1"]
    page.emulate_media(reduced_motion="reduce")
    btn("Next").click()
    btn("Previous").click()
    assert len(page.evaluate("slides")) == 4
    page.emulate_media(reduced_motion="no-preference")
    show("7k/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "exd6")
    btn("Next").click()
    expect(page.locator("[data-square=d5] .piece")).to_have_count(0)
    expect(page.locator("[data-square=d6] .piece")).to_have_count(1)
    assert page.evaluate("slides.at(-1)") == "d6"
    show("7k/P7/8/8/8/8/8/4K3 w - - 0 1", "a8=Q+")
    for sq in ["a7", "a8"]:
        page.locator("[data-square=" + sq + "]").click()
    btn("knight").click()
    expect(page.locator("[data-square=a8]")).to_have_attribute("aria-label", "a8 white knight")
    assert page.evaluate("slides.at(-1)") == "a8"
    btn("Return to game").click()
    for _ in range(3):
        btn("Next").click()
        btn("Previous").click()
    expect(page.locator(".board .piece")).to_have_count(3)
    expect(page.locator("[data-square=a7] .piece")).to_have_count(1)


def optional_ui(page, btn, url, shot):
    """Browser fixtures only. No network, table, or GPU claim."""

    def ready(route):
        status = route.fetch().json()
        status["settings"].update(lc0="fixture", weights="fixture")
        status["neural"] = {"state": "CPU fallback", "name": "Protocol fixture"}
        status["tables"] = {"state": "untrusted", "wdl": 1, "dtz": 0, "pieces": 3, "sha": "fixture"}
        route.fulfill(json=status)

    def result(route):
        route.fulfill(
            json={
                "status": "completed",
                "config": {
                    "nodes": 5000,
                    "pin": {"network": "fixture", "backend": "blas"},
                    "engine": {"name": "Protocol fixture", "state": "CPU fallback"},
                },
                "data": {
                    "preferred": {
                        "san": ["d4"],
                        "visits": 5000,
                        "elapsed": 0.1,
                        "stop": "target",
                        "wdl": [500, 300, 200],
                    },
                    "notes": ["Different preferred moves"],
                    "limitation": "Restricted root unavailable",
                },
            }
        )

    page.route("**/api/status", ready)
    page.route("**/api/games/1/neural", lambda route: route.fulfill(json=123456))
    page.route("**/api/neural/123456", result)
    page.goto(url + "#settings")
    page.reload()
    page.get_by_text("Optional local engines", exact=False).click()
    expect(page.locator("main")).to_contain_text("untrusted")
    expect(page.locator("main")).to_contain_text("CPU fallback")
    page.goto(url + "#review/1")
    btn("Ply 1").click()
    btn("Verify with Lc0").click()
    expect(page.locator(".neural")).to_contain_text("Restricted root unavailable")
    page.locator(".neural").scroll_into_view_if_needed()
    shot("mock-verification")
    btn("Ply 2").click()
    expect(page.locator(".neural")).not_to_contain_text("Restricted root unavailable")
    page.unroute("**/api/neural/123456")
    page.route(
        "**/api/neural/123456",
        lambda route: route.fulfill(
            json={"status": "failed", "error": "Fixture backend failed", "config": {}}
        ),
    )
    btn("Verify with Lc0").click()
    expect(page.locator(".neural")).to_contain_text("Fixture backend failed")
    page.unroute("**/api/neural/123456")
    page.unroute("**/api/games/1/neural")
    page.unroute("**/api/status")
