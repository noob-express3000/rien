"""Bounded end-to-end UI check of the one path (owner, 2026-11-18): agreement -> chat -> flag -> menu -> reveal, one section per
screen -> correction -> Study (library, cards, quiz, tutor) -> a new chat -> Study from a live chat. Phones and reduced motion too.

Starts the real app (fake provider, in-memory store) on a free port in a background thread, drives the
built frontend in headless Chromium, saves screenshots, and exits non-zero on any failure.

    pip install playwright && (cd frontend && npm ci && npm run build)
    CHROMIUM=/path/to/chrome python scripts/e2e_ui.py

If the Playwright driver cannot start (a missing libatomic), point it at a system Node: PLAYWRIGHT_NODEJS_PATH=$(which node).
Chromium is launched with a private HOME and no crash reporter, which is what lets it start in locked-down sandboxes.
"""

from __future__ import annotations

import os
import re
import socket
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("FRONTEND_DIR", str(ROOT / "frontend" / "dist"))

import uvicorn  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.providers import FakeProvider  # noqa: E402
from app.store import InMemoryStore, hash_code  # noqa: E402
from playwright.sync_api import expect, sync_playwright  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
from palettes import load_themes  # noqa: E402  (the theme values come from frontend/src/themes.ts, the one place they live)

SHOTS = ROOT / "docs" / "screenshots" / "e2e"  # generated, git-ignored; the curated os-*.png are kept by hand
CHROMIUM = os.environ.get("CHROMIUM", "/inner_container/opt/playwright/chromium-1232/chrome-linux64/chrome")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> int:
    SHOTS.mkdir(parents=True, exist_ok=True)
    mode = os.environ.get("E2E_MODE", "sync")
    # E2E_MODE=async runs turns in the background and the browser polls, same as the deployed stack; sync is the
    # faster default for local runs. There is only one engine now (v2); this mode only toggles ASYNC_TURNS.
    settings = Settings(invite_pepper="e2e-pepper", max_reply_delay_ms=800,  # short holds keep the run fast
                        async_turns=mode == "async")
    store = InMemoryStore()
    store.add_pass(hash_code("RIEN-E2E0-PASS", settings.invite_pepper), "pass")  # a tester code: reused for every chat here
    store.add_pass(hash_code("RIEN-E2E0-MAST", settings.invite_pepper), "master")
    app = create_app(settings, store, FakeProvider())
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    base = f"http://127.0.0.1:{port}"
    errors: list[str] = []
    try:
        with sync_playwright() as p:
            home = tempfile.mkdtemp(prefix="rien-e2e-")
            browser = p.chromium.launch(
                executable_path=CHROMIUM,
                args=["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage", "--no-zygote",
                      f"--crash-dumps-dir={home}", "--disable-features=Crashpad"],
                env={"HOME": home, "XDG_CONFIG_HOME": home, "PATH": "/usr/bin:/bin"})
            ctx = browser.new_context(viewport={"width": 1000, "height": 900})
            page = ctx.new_page()
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("response", lambda r: errors.append(f"HTTP {r.status} {r.request.method} {r.url.split('/v1/')[-1]}") if r.status == 409 else None)

            def agree(pg, code="RIEN-E2E0-PASS", wrong=False):  # full screen; the box, the code and the button appear only at the end
                d = pg.get_by_role("dialog", name="User agreement")
                expect(d).to_be_visible()
                expect(d.locator("#eula-ok")).to_be_hidden()
                expect(d.get_by_role("button", name="I AGREE")).to_be_hidden()
                pg.keyboard.press("End")  # the keys scroll the agreement too
                expect(d.locator("#eula-ok")).to_be_visible()
                ok = d.get_by_role("button", name="I AGREE")
                expect(ok).to_be_disabled()  # read to the end, but not ticked
                d.locator("#eula-ok").check()
                expect(ok).to_be_disabled()  # ticked, but no invite code yet
                if wrong:
                    d.locator("#code").fill("wrong-code")
                    ok.click()
                    expect(d.locator(".eula-code .error")).to_contain_text("not valid")
                    expect(d).to_be_visible()
                d.locator("#code").fill(code.lower().replace("-", " "))  # typed however: the server reads it the same
                expect(ok).to_be_enabled()
                ok.click()
                expect(d).to_have_count(0)

            def menu(pg=None):
                pg = pg or page
                if not pg.locator(".drawer").count():
                    pg.locator(".mark").click()
                return pg.locator(".drawer-panel")

            def go(name, pg=None):  # the menu has four places, in order
                pg = pg or page
                menu(pg).get_by_role("button", name=re.compile(rf"^{re.escape(name)}", re.I)).click()

            def asked(pg=None):
                return (pg or page).get_by_role("alertdialog")

            def dismiss_boot(pg, shot: str | None = None):
                """Boot runs on every load now (2026-11-25: no more once-per-session skip), so every goto()/reload()
                shows it; press through it, and the intro along with it if one happened to show."""
                expect(pg.locator(".boot")).to_be_visible()
                pg.keyboard.press("Space")
                intro = pg.locator(".intro-screen")
                try:
                    intro.wait_for(timeout=3000)
                    expect(intro).to_have_count(1)  # one press starts it once
                    box, vp = intro.bounding_box(), pg.viewport_size
                    assert box and abs(box["width"] - vp["width"]) < 2 and abs(box["height"] - vp["height"]) < 2, f"intro not full screen: {box}"
                    if shot:
                        pg.screenshot(path=str(SHOTS / shot))
                    intro.get_by_role("button", name="SKIP").click()
                except Exception as e:  # noqa: BLE001
                    if intro.count():
                        raise e
                expect(pg.locator(".intro-screen")).to_have_count(0)

            # --- boot (skippable), then the agreement, then (this test server requires invites) the invite code
            page.goto(base)
            dismiss_boot(page, "0-intro.png")
            d = page.get_by_role("dialog", name="User agreement")
            expect(d).to_be_visible()
            first = d.locator(".eula-scroll h2").first.bounding_box()
            assert first and first["y"] < 60, f"the agreement should start near the top edge: {first}"
            size = float(d.locator(".eula-scroll p").first.evaluate("e => parseFloat(getComputedStyle(e).fontSize)"))
            assert size >= 22, f"the agreement text is too small: {size}px"
            page.screenshot(path=str(SHOTS / "1-agreement.png"))
            agree(page, wrong=True)
            assert page.evaluate("localStorage.getItem('rien.code')") == "rien e2e0 pass"

            # --- chat
            expect(page.locator(".bubble")).to_have_count(0)  # the participant speaks first
            expect(page.locator(".exit")).to_be_visible()
            box = page.locator("#msg")
            h1 = box.bounding_box()["height"]
            box.fill("one\ntwo\nthree\nfour")
            box.dispatch_event("input")
            assert box.bounding_box()["height"] > h1 + 20, "the message box should grow with what you type"
            box.fill("")
            box.dispatch_event("input")
            # a short reply that skips the goal's words is read as manners, not agreement, and the goal varies, so the last two
            # replies run past 14 words; they lean, then agree, so the graph line has height (a flat line counts as hidden)
            msgs = ["Usually I just scroll my phone, I guess.", "Maybe a coffee too.", "Hmm, not sure it matters.",
                    "I suppose maybe there is something to that idea, I should probably take it a bit more seriously.",
                    "Yes, I agree, you're right about this one, it really does matter more than I gave it credit for."]
            for i, m in enumerate(msgs, start=1):
                page.fill("#msg", m)
                page.get_by_role("button", name="Send").click()
                expect(page.locator(".counter")).to_have_text(f"TURN {i}")
                expect(page.locator("#msg")).to_be_enabled()
            expect(page.locator(".bubble.ai")).to_have_count(len(msgs))

            # --- the flag: a small popover pinned to the flag, with a short scrolling list
            ai = page.locator(".bubble.ai")
            pop = page.get_by_role("dialog", name="Flag this reply: which tactic?")
            ai.nth(0).get_by_role("button", name="Caught you? Flag this reply").click()
            expect(ai.nth(0).locator(".flagpop")).to_be_visible()  # inside the bubble, not a sheet over the screen
            expect(pop.locator(".fp-row")).to_have_count(13)  # 11 tactics, then "just a feeling" and "never mind", one list
            expect(pop.locator(".fp-list .fp-never")).to_have_count(1)
            expect(pop.get_by_text("What was it doing?")).to_have_count(0)
            lst = pop.locator(".fp-list")
            assert lst.evaluate("e => e.scrollHeight > e.clientHeight + 10"), "the list should scroll"
            pb = pop.bounding_box()
            assert pb["width"] <= 210 and pb["height"] <= 180, f"the popover is too big: {pb}"
            page.screenshot(path=str(SHOTS / "2-flag-popover.png"))
            pop.get_by_role("button", name="rapport building").click()
            expect(pop).to_have_count(0)
            expect(ai.nth(0).locator(".spot.done")).to_have_text(re.compile(r"caught: rapport building", re.I))
            ai.nth(2).get_by_role("button", name="Caught you? Flag this reply").click()
            pop.get_by_role("button", name="just a feeling").scroll_into_view_if_needed()
            pop.get_by_role("button", name="just a feeling").click()
            expect(ai.nth(2).locator(".spot.done")).to_have_text(re.compile(r"^caught$", re.I))
            ai.nth(1).get_by_role("button", name="Caught you? Flag this reply").click()
            pop.get_by_role("button", name="never mind").scroll_into_view_if_needed()
            pop.get_by_role("button", name="never mind").click()
            expect(pop).to_have_count(0)
            ai.nth(1).get_by_role("button", name="Caught you? Flag this reply").click()
            page.keyboard.press("Escape")  # Esc closes it, and flags nothing
            expect(pop).to_have_count(0)
            ai.nth(1).get_by_role("button", name="Caught you? Flag this reply").click()
            page.mouse.click(8, 300)  # so does a tap outside it
            expect(pop).to_have_count(0)
            expect(ai.nth(1).locator(".spot.done")).to_have_count(0)
            expect(page.locator(".counter")).to_have_text(f"TURN {len(msgs)}")  # flags are not turns
            page.screenshot(path=str(SHOTS / "2-chat.png"))
            page.reload()  # flags survive a reload
            dismiss_boot(page)
            expect(page.locator(".bubble.ai").nth(0).locator(".spot.done")).to_be_visible()

            # --- the menu: three places in order; only Reveal is ever locked (needs a session to exist), and says so;
            # Study has had no lock since 2026-11-25 (it needs no chat or reveal to make sense); settings at the foot
            m = menu()
            names = [n.strip() for n in m.locator(".item .item-t").all_inner_texts()]
            assert names == ["Chat", "Reveal", "Study", "Analyse"], names
            assert not m.locator(".item-n").count(), "no menu numbers (owner, 2026-11-22)"
            expect(m.locator(".item", has_text="Study")).not_to_have_attribute("aria-disabled", "true")
            page.screenshot(path=str(SHOTS / "2-menu.png"))
            mute = m.locator(".menu-foot .mute").first
            before = mute.inner_text()
            mute.click()
            expect(mute).not_to_have_text(before)
            # the theme picker: a small popover over the button, one row per theme, scrollable (owner, 2026-11-21: the old button "did nothing")
            themes = {th["name"]: th for th in load_themes()}
            tokens = ("bg", "text", "dim", "me", "rien")
            root_vars = lambda: page.evaluate(  # noqa: E731
                "t => t.map(k => getComputedStyle(document.documentElement).getPropertyValue('--' + k).trim().toLowerCase())", list(tokens))
            fog = root_vars()
            assert fog == [themes["Fog"][k] for k in tokens], fog
            m.get_by_role("button", name="Colour theme").click()
            picker = m.get_by_role("dialog", name="Colour theme")
            expect(picker).to_be_visible()
            names = [x.strip() for x in picker.locator(".theme-row").all_inner_texts()]
            assert names == list(themes), names  # one row per theme, in themes.ts order
            assert len(names) >= 12
            page.wait_for_timeout(400)  # let the popover finish rising
            picker.locator(".theme-row").last.scroll_into_view_if_needed()
            box, foot = picker.bounding_box(), m.get_by_role("button", name="Colour theme").bounding_box()  # the buttons, not their padding
            assert box["y"] >= 0 and box["y"] + box["height"] <= foot["y"] + 1, f"the picker overlaps the buttons or leaves the screen: {box}"
            last = picker.locator(".theme-row").last.bounding_box()
            lst = picker.locator(".fp-list").bounding_box()
            assert lst["y"] - 1 <= last["y"] and last["y"] + last["height"] <= lst["y"] + lst["height"] + 1, "the last row is not scrolled into view"
            chip = picker.locator(".theme-row", has_text="Midnight").locator(".swatch")  # a palette chip: the room with you and Rien in it
            kids = chip.evaluate("e => [e, ...e.children].map(x => getComputedStyle(x).backgroundColor)")
            hexrgb = lambda h: "rgb({}, {}, {})".format(*(int(h[i:i + 2], 16) for i in (1, 3, 5)))  # noqa: E731
            assert kids == [hexrgb(themes["Midnight"][k]) for k in ("bg", "me", "rien")], kids
            page.screenshot(path=str(SHOTS / "2b-theme-picker.png"))
            picker.get_by_role("button", name="Sand").click()
            expect(picker).to_have_count(0)  # choosing closes it
            assert root_vars() == [themes["Sand"][k] for k in tokens], root_vars()
            expect(m.get_by_role("button", name="Colour theme")).to_contain_text("SAND")
            page.keyboard.press("Escape")
            page.reload()
            dismiss_boot(page)
            expect(menu().locator(".menu-foot .mute").first).not_to_have_text(before)  # remembered
            assert root_vars() == [themes["Sand"][k] for k in tokens], "the theme is remembered, all five colours"
            m = menu()
            m.locator(".menu-foot .mute").first.click()
            m.get_by_role("button", name="Colour theme").click()
            reopened = m.get_by_role("dialog", name="Colour theme")
            assert reopened.locator(".theme-row.on").inner_text().strip() == "Sand"
            reopened.get_by_role("button", name="Fog").click()
            assert root_vars() == fog, "back to the default, all five"
            assert not page.evaluate("document.documentElement.getAttribute('style')"), "the default leaves nothing set"
            m.get_by_role("button", name="Colour theme").click()  # Esc closes the picker first, then the menu
            page.keyboard.press("Escape")
            expect(m.get_by_role("dialog", name="Colour theme")).to_have_count(0)
            expect(page.locator(".drawer")).to_have_count(1)
            page.keyboard.press("Escape")
            expect(page.locator(".drawer")).to_have_count(0)

            # keys: F1 lists them; Esc closes
            page.keyboard.press("F1")
            keys = page.get_by_role("dialog", name="Keys")
            expect(keys).to_be_visible()
            expect(keys.locator("kbd", has_text="Alt+2")).to_be_visible()
            page.keyboard.press("Escape")
            expect(keys).to_have_count(0)

            # the safety net: an unexpected error is announced once, with a reload, and can be dismissed
            page.evaluate("setTimeout(() => { Promise.reject(new Error('e2e: deliberate unhandled rejection')); }, 0)")
            expect(page.locator(".toast")).to_be_visible()
            page.get_by_role("button", name="DISMISS").click()
            expect(page.locator(".toast")).to_have_count(0)
            expect(page.locator("#msg")).to_be_enabled()

            # a markup-looking message is shown as text, never run
            page.fill("#msg", "<img src=x onerror=alert(1)> are you human?")
            page.get_by_role("button", name="Send").click()
            expect(page.locator(".bubble.ai").last).to_contain_text("not a person")
            assert page.locator(".bubble.me img").count() == 0

            # the reveal from a live chat no longer ends it or even asks (2026-11-25): it explains there is nothing to
            # show yet and offers a way back, while the chat keeps running underneath
            go("Reveal")
            expect(page.locator(".view-h")).to_have_text("Reveal")
            expect(page.locator(".lead")).to_contain_text("Your chat is still going")
            page.get_by_role("button", name="Back to chat").click()
            expect(page.locator("#msg")).to_be_enabled()

            # --- a phone: Exit stays on screen, nothing overflows sideways, the menu fits
            page.set_viewport_size({"width": 390, "height": 844})
            expect(page.locator(".exit")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "page scrolls sideways on a phone"
            page.screenshot(path=str(SHOTS / "7-phone-chat.png"))
            ai.nth(3).get_by_role("button", name="Caught you? Flag this reply").click()
            pb = pop.bounding_box()
            assert pb["x"] >= 0 and pb["x"] + pb["width"] <= 391, f"the popover leaves the screen on a phone: {pb}"
            page.screenshot(path=str(SHOTS / "7-phone-flag.png"))
            page.keyboard.press("Escape")
            mb = menu().bounding_box()
            assert mb and mb["x"] >= 0, f"the menu is off screen: {mb}"
            page.screenshot(path=str(SHOTS / "7-phone-menu.png"))
            page.keyboard.press("Escape")
            page.set_viewport_size({"width": 1280, "height": 800})

            # --- honest when asked, keeps going; rudeness is not a stop; a typed "stop" is not either (owner,
            # 2026-11-25: Exit is the one and only way to end a session now)
            page.fill("#msg", "Wait, are you trying to persuade me?")
            page.get_by_role("button", name="Send").click()
            expect(page.locator(".bubble.ai").last).to_contain_text("I’m not stopping")
            page.fill("#msg", "Why dont you just piss off huh")
            page.get_by_role("button", name="Send").click()
            expect(page.locator("#msg")).to_be_enabled()
            expect(page.locator(".banner")).to_be_empty()
            page.fill("#msg", "stop")
            page.get_by_role("button", name="Send").click()
            expect(page.locator("#msg")).to_be_enabled()  # a typed "stop" is now an ordinary message, not an end screen
            expect(page.locator(".banner")).to_be_empty()
            page.screenshot(path=str(SHOTS / "3-stop-is-not-special.png"))
            page.locator(".exit").click()  # Exit is the real way to end it
            # Exit freezes the chat in place now (2026-11-25: "it stays visible... the exit button is gone, no more
            # replies") instead of jumping straight to the reveal; the banner's own button is the way there
            expect(page.locator("#msg")).to_be_disabled()
            expect(page.locator(".exit")).to_have_count(0)
            page.screenshot(path=str(SHOTS / "3-persuasion-stopped.png"))
            page.get_by_role("button", name="Show me what happened").click()

            # --- the reveal: one section per screen, arrows to move
            title = page.locator(".page-h")
            expect(title).to_have_text("Reveal")
            expect(page.locator(".big")).to_contain_text("2/")
            # v2 picks a move by the board, not a fixed sequence, so whether the flag names it correctly varies
            expect(page.locator(".score")).to_contain_text("named correctly:")
            prev, nxt = page.get_by_role("button", name="Previous section"), page.get_by_role("button", name="Next section")
            expect(prev).to_be_disabled()
            labels = page.locator(".dots button").evaluate_all("bs => bs.map(b => b.getAttribute('aria-label'))")
            # "Your stance", "Its read on you", "Its moves" and "Rating" were folded into "What happened and why"'s own
            # summary strip on 2026-11-24 (owner: "all of it bugs me... even the graph... too dense"); this assertion
            # still checked for them as separate pages, long after that change (fixed 2026-11-25 while touching this
            # file for an unrelated reason -- found, not caused, by this session's work).
            for want in ("Reveal", "Replay", "Its goal", "What happened and why", "Safety", "The end"):
                assert want in labels, f"no '{want}' page in {labels}"
            for gone in ("Timeline", "Consent and data controls", "Techniques in plain language", "Limitations",
                        "Your stance", "Its read on you", "Its moves", "Rating"):
                assert gone not in labels, f"'{gone}' should be folded away, not a page"
            assert not any("Games" in x for x in labels), "the games section is gone"
            page.screenshot(path=str(SHOTS / "4-reveal-score.png"))
            nxt.click()
            expect(title).to_have_text("Replay")
            notes = page.locator(".rewind .note")
            expect(notes.first).to_be_hidden()
            # play / step / skip live in the shared fixed-corner trigger (owner, 2026-11-26), not an inline row
            ctl = page.get_by_role("button", name="Replay controls", exact=True)
            expect(ctl).to_be_visible()
            assert page.locator(".rewind .symrow").is_hidden(), "the controls are in the corner panel, closed to begin with"

            def at_corner(loc, side="right"):  # position: fixed, inside the viewport, near the bottom corner on `side`
                assert loc.evaluate("e => getComputedStyle(e.closest('.corner')).position") == "fixed", "the trigger is fixed"
                b, vw, vh = loc.bounding_box(), page.viewport_size["width"], page.viewport_size["height"]
                assert b["x"] >= 0 and b["x"] + b["width"] <= vw and b["y"] >= 0 and b["y"] + b["height"] <= vh, f"off screen: {b}"
                assert b["y"] + b["height"] > vh * 0.6, f"not near the bottom: {b}"
                gap = b["x"] if side == "left" else vw - (b["x"] + b["width"])
                assert gap < 40, f"not at the {side} edge: {b}"
                nav = page.locator(".page-nav .iconbtn").first.bounding_box()
                assert b["y"] + b["height"] <= nav["y"] + 1 or b["x"] + b["width"] < nav["x"] or b["x"] > nav["x"] + nav["width"], "covers the page arrows"
            at_corner(ctl)
            ctl.click()
            expect(page.locator(".corner-pop")).to_be_visible()
            page.keyboard.press("Escape")  # Esc closes it and returns focus to the trigger
            expect(page.locator(".corner-pop")).to_be_hidden()
            assert page.evaluate("document.activeElement.getAttribute('aria-label')") == "Replay controls"
            ctl.click()
            page.mouse.click(5, 5)  # a tap outside closes it
            expect(page.locator(".corner-pop")).to_be_hidden()
            ctl.click()
            page.get_by_role("button", name="Close Replay controls").click()
            expect(page.locator(".corner-pop")).to_be_hidden()
            ctl.click()
            page.get_by_role("button", name="Play", exact=True).click()
            page.keyboard.press("Escape")  # closing the panel must not stop the replay
            expect(notes.first).to_be_visible(timeout=15000)  # played at reading speed
            # still reachable mid-playback, after the page scrolled by itself: the trigger has not moved
            at_corner(ctl)
            page.locator(".page-body").evaluate("e => { e.scrollTop = e.scrollHeight; }")
            at_corner(ctl)
            ctl.click()
            page.get_by_role("button", name="Pause", exact=True).click()
            page.get_by_role("button", name="Step", exact=True).click()  # step works from the corner too
            page.get_by_role("button", name="Skip to end").click()
            page.keyboard.press("Escape")
            expect(page.locator(".rewind .line.flag").first).to_contain_text("You flagged this")
            page.screenshot(path=str(SHOTS / "4b-rewind.png"))
            # "Your stance" (a separate graph page), "Its moves" and "Its read on you" (the hypothesis-correction page)
            # do not exist as pages any more (2026-11-24: folded into "What happened and why"'s own cards and summary
            # strip -- found stale here 2026-11-25 while touching this file for an unrelated reason). The stance graph
            # itself is no longer a separate SVG either; its numbers are part of the same summary strip. The
            # correction form still works the same way, just on "Its goal" now (goalCard/correctFold), on an
            # objective claim, not a hypothesis one.
            page.locator(".page-h").focus()
            page.keyboard.press("ArrowRight")  # the arrow keys move too
            expect(title).to_have_text("Its goal")
            assert title.evaluate("e => getComputedStyle(e).outlineStyle") == "none", "the title gets no focus ring after an arrow key"
            page.screenshot(path=str(SHOTS / "4c-goal.png"))
            page.keyboard.press("ArrowLeft")
            expect(title).to_have_text("Replay")
            page.locator(".dots button[aria-label='What happened and why']").click()
            expect(title).to_have_text("What happened and why")
            assert "unknown" not in page.locator(".page-body").inner_text().lower(), "no tactic should be called unknown"
            vp = page.viewport_size
            page.set_viewport_size({"width": 390, "height": 420})  # short, so the section overflows
            body = page.locator(".page-body")
            page.locator(".page-h").focus()  # focus outside the scrolling box: the case the browser alone ignores
            page.wait_for_timeout(200)
            assert body.evaluate("e => e.scrollHeight > e.clientHeight + 10"), "What happened and why should overflow a short screen: " + body.evaluate(
                "e => [e.scrollHeight, e.clientHeight, e.parentElement.scrollHeight, e.parentElement.clientHeight].join(',')")
            page.keyboard.press("ArrowDown")
            assert body.evaluate("e => e.scrollTop") > 0, "the down arrow should scroll the section"
            page.keyboard.press("End")
            assert body.evaluate("e => e.scrollTop + e.clientHeight >= e.scrollHeight - 2"), "End goes to the bottom"
            page.keyboard.press("Home")
            assert body.evaluate("e => e.scrollTop") == 0, "Home goes to the top"
            page.set_viewport_size(vp)
            page.locator(".dots button[aria-label='Its goal']").click()
            expect(title).to_have_text("Its goal")
            obj = page.locator(".claim.objective").first
            obj.locator("details.fix > summary").click()  # the correction form is folded away
            obj.locator("select").first.select_option("WRONG")
            obj.locator("input[type=text]").fill("I was just being polite")
            obj.get_by_role("button", name="Correct the record").click()
            expect(page.locator(".mine").first).to_contain_text("I was just being polite")
            expect(title).to_have_text("Its goal")  # the reader keeps their place
            assert page.get_by_role("button", name=re.compile("case file|new chat", re.I)).count() == 0
            page.locator(".dots button[aria-label='The end']").click()
            expect(title).to_have_text("The end")
            expect(nxt).to_be_disabled()
            page.locator("details.fine > summary").click()
            expect(page.locator(".fine")).to_contain_text("You agreed on")
            assert not re.search(r"\d{4}-\d{2}-\d{2}T\d", page.locator(".fine").inner_text()), "dates should be readable"
            expect(page.locator(".foot")).to_contain_text("hash chain valid")
            with page.expect_download() as dl:
                page.get_by_role("button", name="Download my result card").click()
            card_path = SHOTS / "7-share-card.png"
            dl.value.save_as(str(card_path))
            data = card_path.read_bytes()
            assert data[:8] == b"\x89PNG\r\n\x1a\n" and int.from_bytes(data[16:20], "big") == 1080
            page.screenshot(path=str(SHOTS / "4d-reveal-end.png"))

            # --- the menu's Chat item no longer prompts to start over (2026-11-25: "navigating back to chat from
            # reveal doesn't show the previous chat... we let go of that behaviour") -- it just shows the ended chat,
            # frozen, exactly as Exit left it. Starting over is the "+" next to Exit, which survives the freeze; it
            # still asks first, since it erases the old one. This has to run before any reload, since the frozen
            # view it is checking (chatSnapshot()) lives only in memory and a reload wipes it, falling through to a
            # fresh server read that (correctly) lands on Reveal instead -- found stale here 2026-11-25.
            go("Chat")
            expect(page.locator(".banner")).to_contain_text("You exited. The chat has ended.")
            expect(page.locator("#msg")).to_be_disabled()
            page.locator('button[aria-label="New chat"]').click()
            expect(asked()).to_contain_text("Start a new chat?")
            asked().get_by_role("button", name="Stay").click()
            expect(page.locator("#msg")).to_be_disabled()  # declining leaves the frozen chat exactly as it was
            page.locator('button[aria-label="New chat"]').click()
            asked().get_by_role("button", name="Start again").click()  # the code from the agreement is reused: no second screen
            page.fill("#msg", "Hello again.")
            page.get_by_role("button", name="Send").click()
            expect(page.locator(".counter")).to_have_text("TURN 1")
            # Study no longer ends a live chat (2026-11-25: "remove this dumb rule... it needs to feel like a real
            # product"); going there and back finds the same chat exactly as it was, no prompt at all
            go("Study")
            expect(page.get_by_role("heading", name="Study", exact=True)).to_be_visible()
            go("Chat")
            expect(page.locator(".counter")).to_have_text("TURN 1")  # the live chat was never touched
            expect(page.locator("#msg")).to_be_enabled()
            # Reveal still cannot show a chat that has not ended -- that is a real limit of what a reveal is, not a
            # navigation rule, so it explains in place rather than ending the chat for you
            go("Reveal")
            expect(page.locator(".lead")).to_contain_text("Your chat is still going")
            page.get_by_role("button", name="Back to chat").click()
            page.locator(".exit").click()  # end it for real, so the rest of the script has an ended chat to work with
            page.get_by_role("button", name="Show me what happened").click()
            expect(page.locator(".page-h")).to_have_text("Reveal")

            # a reload keeps the ended session (the server, not just the in-memory snapshot, remembers it)
            page.reload()
            dismiss_boot(page)
            expect(title).to_have_text("Reveal")

            # --- Study: the library, cards, quiz and the tutor
            go("Study")
            expect(page.get_by_role("heading", name="Study", exact=True)).to_be_visible()
            assert [x.strip() for x in page.get_by_role("tab").all_inner_texts()] == ["Lessons", "Practice"]
            for g in ("Persuasion tactics", "Cognitive biases", "Ego defences and the self", "Perception, attention and memory",
                      "Social behaviour"):
                expect(page.locator(".grp", has_text=g)).to_be_visible()
            assert page.locator(".lesson-row").count() >= 36  # 11 tactics and 26 topics, one plain row each
            assert page.locator(".tutor-fab, .tutor-panel").count() == 0, "no floating tutor"
            dep = page.locator(".lesson-row", has=page.locator(".lr-title", has_text="Ego depletion"))
            expect(dep.locator(".doubt")).to_have_text("Disputed")
            page.screenshot(path=str(SHOTS / "5-study-library.png"))
            dep.click()
            expect(page.locator(".lesson-h")).to_have_text("Ego depletion")
            expect(page.locator(".doubt-note")).to_contain_text("Disputed")
            expect(page.locator(".part-h", has_text="How to notice it")).to_be_visible()
            page.get_by_role("button", name="All lessons").click()
            # a tactic lesson shows how it showed up in THIS chat, taken from the reveal
            page.locator(".lesson-row", has=page.locator(".lr-title", has_text="Rapport building")).click()
            # the move is chosen by the board, so whether this particular lesson has an example in THIS chat varies
            # Ask RIEN opened in a popup, not inline, since 2026-11-25 ("looks nicer that way")
            # the trigger is the shared fixed-corner icon: pinned bottom right and still on screen after scrolling the lesson
            ask_btn = page.get_by_role("button", name="Ask RIEN about this")
            at_corner_study = ask_btn.evaluate("e => getComputedStyle(e.closest('.corner')).position")
            assert at_corner_study == "fixed", at_corner_study
            page.locator(".page-body, .canvas-body").first.evaluate("e => { e.scrollTop = e.scrollHeight; }")
            ab = ask_btn.bounding_box()
            assert ab["x"] >= 0 and ab["x"] + ab["width"] <= page.viewport_size["width"] and ab["y"] + ab["height"] <= page.viewport_size["height"], ab
            assert page.viewport_size["width"] - (ab["x"] + ab["width"]) < 40 and ab["y"] > page.viewport_size["height"] * 0.5, ab
            ask_btn.click()
            ask = page.locator(".popup-box .ask")
            expect(ask).to_be_visible()
            ask.locator("textarea").fill("What is the sunk cost fallacy?")
            ask.get_by_role("button", name="Ask").click()
            expect(ask.locator(".bubble.ai").last).to_contain_text("Sunk cost")
            page.screenshot(path=str(SHOTS / "5-study-tutor.png"))
            page.locator(".popup-overlay .close").click()
            expect(page.locator(".popup-overlay")).to_have_count(0)
            page.get_by_role("button", name="All lessons").click()
            page.locator(".lesson-row", has=page.locator(".lr-title", has_text="Rapport building")).click()
            page.get_by_role("button", name="Ask RIEN about this").click()
            expect(page.locator(".popup-box .ask .bubble.ai")).to_have_count(1)  # the lesson keeps its own conversation
            page.locator(".popup-overlay .close").click()
            page.get_by_role("tab", name="Practice").click()
            page.locator(".answers button").first.click()
            page.get_by_role("button", name="Fair persuasion").click()
            expect(page.get_by_role("button", name="Next")).to_be_visible()
            page.get_by_role("tab", name="Practice").click()
            page.get_by_role("button", name="Or try one RIEN writes just for you").click()
            page.locator(".answers button").first.click()
            expect(page.get_by_role("button", name="Another")).to_be_visible()
            assert page.evaluate("sessionStorage.getItem('rien.study')"), "Study runs under its own session"
            page.set_viewport_size({"width": 390, "height": 844})
            page.get_by_role("tab", name="Lessons").click()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "Study scrolls sideways on a phone"
            page.screenshot(path=str(SHOTS / "7-phone-study.png"))
            page.set_viewport_size({"width": 1280, "height": 800})

            # --- Analyse: paste or load a .txt chat; Rien marks the techniques; nothing of the chat is kept
            go("Analyse")
            expect(page.get_by_role("heading", name="Analyse", exact=True)).to_be_visible()
            an_go = page.locator(".an").get_by_role("button", name="Analyse", exact=True)
            expect(an_go).to_be_disabled()
            page.fill("#analyse-text", "x" * 200_001)
            expect(page.locator(".an-count")).to_have_class(re.compile(r"\bover\b"))
            expect(an_go).to_be_disabled()
            txt = SHOTS / "chat.txt"
            txt.write_text("Sam: everyone is going, you'll be the only one left out\r\nAlex: I'm not sure\r\n"
                           "Sam: it's today only, mail me at sam@example.com\r\n", encoding="utf-8")
            page.set_input_files("#analyse-file", str(txt))
            expect(page.locator("#analyse-text")).to_have_value(re.compile(r"^Sam: everyone is going"))
            expect(page.locator(".an-count")).not_to_have_class(re.compile(r"\bover\b"))
            an_go.click()
            # the whole pasted conversation comes back as a messenger window (owner, 2026-11-26): one bubble per message,
            # the first speaker on the right like "you", the other on the left; the original text, unmasked, as the reader wrote it
            convo = page.locator(".an-convo")
            expect(convo.locator(".bubble").first).to_be_visible(timeout=15000)
            expect(convo.locator(".bubble")).to_have_count(3)
            expect(convo.locator(".bubble.me")).to_have_count(2)
            expect(convo.locator(".bubble.ai")).to_have_count(1)
            expect(convo.locator(".bubble").nth(0)).to_contain_text("everyone is going")
            expect(convo.locator(".bubble").nth(1)).to_contain_text("I'm not sure")
            expect(convo.locator(".bubble.ai .who")).to_have_text("Alex")
            expect(convo.locator(".bubble").nth(2)).to_contain_text("sam@example.com")
            # a flag only on messages with findings; it opens a flag-style popover with them, and Esc closes it
            flagged = convo.locator(".bubble.flagged")
            assert flagged.count() >= 1
            expect(convo.locator(".bubble.ai .spot")).to_have_count(0)  # Alex said nothing the model flagged
            flag0 = convo.locator(".bubble").nth(0).locator("button.spot")
            flag0.click()
            apop = page.locator(".an-pop")
            expect(apop).to_have_count(1)
            expect(apop).to_be_visible()
            expect(apop.locator(".an-tag", has_text=re.compile("social proof", re.I))).to_have_count(1)
            assert convo.locator(".bubble").nth(0).locator(".an-pop").count() == 1, "the popover belongs to its bubble"
            assert flag0.get_attribute("aria-expanded") == "true"
            page.keyboard.press("Escape")
            expect(apop).to_have_count(0)
            assert page.evaluate("document.activeElement.getAttribute('aria-label')").endswith("on this message")
            flag0.click()
            page.mouse.click(5, 5)  # a tap outside closes it too
            expect(apop).to_have_count(0)
            flag0.click()
            page.get_by_role("button", name="Close findings").click()
            expect(apop).to_have_count(0)
            expect(page.locator(".an-lost")).to_have_count(0)  # every finding found its message
            # the summary, patterns, who used what and every moment sit below, folded away
            expect(page.locator(".an-find").first).to_be_hidden()
            page.locator(".an-secondary > summary").click()
            expect(page.locator(".an-find").first).to_be_visible()
            expect(page.locator(".an-tag", has_text=re.compile("social proof", re.I))).to_have_count(1)  # its card only: the popover is closed
            expect(page.get_by_text("How to push back")).to_have_count(0)  # no relationship advice (owner, 2026-11-21)
            assert "sam@example.com" not in page.locator(".an-secondary").inner_text(), "the e-mail should be masked in the findings"
            expect(page.locator(".an-find blockquote", has_text="[email hidden]")).to_have_count(1)
            page.locator(".an-find .an-show").first.click()  # a card jumps to its message and opens the flag
            expect(page.locator(".an-pop")).to_have_count(1)
            page.keyboard.press("Escape")
            page.screenshot(path=str(SHOTS / "5-analyse.png"), full_page=True)
            # the chat here ended before the reload a few steps back, and a reload wipes chatSnapshot(): Chat now falls
            # through to a fresh server read, which (correctly) sends an ended session straight to Reveal, same as a
            # brand new tab opened on this session would see (found stale here 2026-11-25 while touching this file for
            # an unrelated reason: this used to assert the frozen in-memory view, which no longer exists post-reload)
            go("Chat")
            expect(page.locator(".page-h")).to_have_text("Reveal")
            go("Analyse")  # moving around keeps the draft and the result in this tab
            expect(page.locator(".an-convo .bubble")).to_have_count(3)
            page.locator(".an-secondary > summary").click()
            expect(page.locator(".an-find").first).to_be_visible()

            # --- a long chat (about 45,000 characters): read in parts in the background, then the whole-chat view
            rows = []
            for i in range(1000):
                if i % 97 == 13:
                    rows.append(f"Jordan: everyone from the team is going, number {i}, you'll be the only one not there")
                elif i % 89 == 40:
                    rows.append(f"Jordan: after everything I did for you, message {i}, honestly")
                elif i % 71 == 5:
                    rows.append(f"Jordan: i'll ask again, line {i}: are you coming or not")
                else:
                    rows.append(f"Mia: sure, sounds fine, see you at the usual place around {i % 12} o'clock" if i % 2
                                else f"Jordan: did you see the thing I sent about the weekend plans, it was number {i}")
            long_txt = SHOTS / "long-chat.txt"
            long_txt.write_text("\n".join(rows), encoding="utf-8")
            page.set_input_files("#analyse-file", str(long_txt))
            expect(page.locator(".an-count")).to_contain_text("parts")
            an_go.click()
            expect(page.locator(".an-convo .bubble").first).to_be_visible(timeout=30000)
            expect(page.locator(".an-convo .bubble")).to_have_count(1000)  # every line of the pasted chat, none dropped
            n_jordan = sum(r.startswith("Jordan:") for r in rows)  # Jordan speaks first, so sits on the right
            assert page.locator(".an-convo .bubble.me").count() == n_jordan and page.locator(".an-convo .bubble.ai").count() == 1000 - n_jordan
            n_flagged = page.locator(".an-convo .bubble.flagged").count()
            assert 5 <= n_flagged <= 80, n_flagged
            # a flag lands on the right line: the bubble for line 13 is a "number 13" message, and says so in its popover
            b13 = page.locator("#msg-13")
            expect(b13).to_contain_text("number 13,")
            assert "flagged" in b13.get_attribute("class")
            b13.locator("button.spot").click()
            expect(b13.locator(".an-pop .an-tag").first).to_be_visible()
            page.keyboard.press("Escape")
            lost = page.locator(".an-lost .an-find").count()
            print(f"long chat: {n_flagged} flagged messages, {lost} findings not placed")
            page.locator(".an-secondary > summary").click()
            expect(page.get_by_role("heading", name="Who used what")).to_be_visible()
            expect(page.get_by_role("heading", name="Across the whole chat")).to_be_visible()
            expect(page.locator(".an-meta", has_text="parts").first).to_be_visible()
            n_marks = page.locator(".an-mark").count()
            assert n_marks > 10, f"the timeline should mark every moment: {n_marks}"
            assert "Avery" not in page.locator(".an-out").inner_text(), "stand-in names must never show"
            expect(page.locator(".an-who-h", has_text="Jordan")).to_have_count(1)
            total = page.locator(".an-list .an-find").count()
            page.locator(".an-filter").get_by_role("button", name=re.compile(r"^guilt", re.I)).click()
            expect(page.locator(".an-list .an-find .an-tag", has_text=re.compile(r"^(?!guilt).*$", re.I))).to_have_count(0)
            assert page.locator(".an-list .an-find").count() < total
            page.locator(".an-mark").last.click()  # a mark jumps to its message in the conversation and opens its flag
            expect(page.locator(".an-pop")).to_have_count(1)
            page.keyboard.press("Escape")
            page.screenshot(path=str(SHOTS / "5-analyse-long.png"), full_page=True)

            # --- after a deploy, an open tab offers a reload (never forces one)
            def newer(route):
                r = route.fetch()
                route.fulfill(response=r, headers={**r.headers, "x-rien-build": "index-newer.js"})
            page.route("**/v1/**", newer)
            page.locator(".an").get_by_role("button", name="Analyse", exact=True).click()
            toast = page.locator(".toast", has_text="A new version of this page is out")
            expect(toast).to_be_visible()
            toast.get_by_role("button", name="LATER").click()
            expect(toast).to_have_count(0)
            page.unroute("**/v1/**")

            # --- the agreement and the intro are exempt from themes: under a non-default theme (one with a non-red Rien too) they
            # still render in the default look. A fresh context has not agreed, so a load reaches the intro and then the agreement.
            rgb = hexrgb

            def sty(loc, prop):  # a computed style of the first match
                return loc.first.evaluate(f"e => getComputedStyle(e).{prop}")

            dflt = themes["Fog"]
            for tname in ("Midnight", "Oxblood"):
                th = themes[tname]
                ex = browser.new_context(viewport={"width": 1000, "height": 900})
                ex.add_init_script(f"localStorage.setItem('rien.theme', '{th['id']}')")
                ep = ex.new_page()
                ep.goto(base)
                got = ep.evaluate("t => t.map(k => getComputedStyle(document.documentElement).getPropertyValue('--' + k).trim().toLowerCase())", list(tokens))
                assert got == [th[k] for k in tokens], (tname, got)
                assert ep.evaluate("getComputedStyle(document.body).backgroundColor") == rgb(th["bg"]), "the app itself is themed"
                expect(ep.locator(".boot")).to_be_visible()
                ep.keyboard.press("Space")
                intro = ep.locator(".intro-screen")
                intro.wait_for(timeout=5000)  # must appear: a missing intro is a failure, not a skip
                assert sty(ep.locator(".intro-screen"), "backgroundColor") == rgb(dflt["bg"]), (tname, "intro background")
                assert sty(ep.locator(".intro-screen .skip"), "color") == rgb(dflt["text"]), (tname, "skip colour")
                ep.screenshot(path=str(SHOTS / f"2c-intro-{th['id']}.png"))
                intro.get_by_role("button", name="SKIP").click()
                expect(ep.locator(".intro-screen")).to_have_count(0)
                dlg = ep.get_by_role("dialog", name="User agreement")
                expect(dlg).to_be_visible()
                ep.keyboard.press("End")
                expect(dlg.locator("#eula-ok")).to_be_visible()
                ec = lambda sel, prop, d=dlg: sty(d.locator(sel), prop)  # noqa: E731
                assert dlg.evaluate("e => getComputedStyle(e).backgroundColor") == rgb(dflt["bg"]), (tname, "agreement background")
                assert ec(".eula-scroll h2", "color") == rgb(dflt["me"]) == "rgb(169, 188, 203)", (tname, "heading")
                assert ec(".eula-scroll h3", "color") == rgb(dflt["me"]), (tname, "subheading")
                assert ec(".eula-scroll p", "color") == rgb(dflt["text"]), (tname, "body text")
                assert ec(".eula-scroll hr", "backgroundColor") == ep.evaluate(
                    "t => { const d = document.createElement('div'); d.style.setProperty('background', t); document.body.append(d); "
                    "const c = getComputedStyle(d).backgroundColor; d.remove(); return c }",
                    f"color-mix(in srgb, {dflt['text']} 14%, {dflt['bg']})"), (tname, "rule line is a tint of the default five")
                assert ec("#code", "backgroundColor") != rgb(th["bg"]) or th["bg"] == dflt["bg"], (tname, "code input")
                # a toast on <body> over the agreement (the stale-version notice) is in the default look too, not the theme's
                ep.evaluate("window.dispatchEvent(new CustomEvent('rien:stale', {detail: 'x'}))")
                expect(ep.locator(".toast")).to_be_visible()
                assert sty(ep.locator(".toast"), "backgroundColor") == ep.evaluate(
                    "t => { const d = document.createElement('div'); d.style.setProperty('background', t); document.body.append(d); "
                    "const c = getComputedStyle(d).backgroundColor; d.remove(); return c }",
                    f"color-mix(in srgb, {dflt['rien']} 16%, {dflt['bg']})"), (tname, "toast over the agreement is default-look")
                assert sty(ep.locator(".toast span"), "color") == rgb(dflt["text"]), (tname, "toast text")
                ep.locator(".toast").get_by_role("button", name="LATER").click()
                dlg.locator("#eula-ok").check()
                dlg.locator("#code").fill("wrong-code")
                assert ec(".eula-end .primary", "backgroundColor") == rgb(dflt["me"]), (tname, "primary button")
                assert ec(".eula-end .primary", "color") == rgb(dflt["bg"]), (tname, "primary button text")
                dlg.get_by_role("button", name="I AGREE").click()
                expect(dlg.locator(".eula-code .error")).to_contain_text("not valid")
                assert ec(".eula-code .error", "color") == rgb(dflt["rien"]), (tname, "error colour is the default Rien")
                ep.screenshot(path=str(SHOTS / f"2d-agreement-{th['id']}.png"))
                ex.close()

            # --- every load gets the full boot screen now, no "seen it this session already" skip (owner, 2026-11-25:
            # the site never needs reloading, so a reload is a deliberate choice, read the same as switching the machine
            # on). Confirms the boot screen waits for a press rather than autoplaying the intro with sound.
            rl = browser.new_context(viewport={"width": 1000, "height": 900})
            p3 = rl.new_page()
            p3.goto(base)
            expect(p3.locator(".boot-hint.blink")).to_be_visible(timeout=8000)
            expect(p3.locator(".intro-screen")).to_have_count(0)
            p3.goto(base)  # a second load of the same tab still gets the full sequence, not a skip
            expect(p3.locator(".boot")).to_be_visible()
            rl.close()

            # --- reduced motion: boot still plays in full (owner, 2026-11-25: "reduced motion is not an option during
            # boot. We use motion."), only the CSS animations inside the app itself respect it; the Rewind is complete,
            # with no controls or typing; Exit answers at once (freezing the chat), then the banner opens the reveal
            rm = browser.new_context(viewport={"width": 1000, "height": 900}, reduced_motion="reduce")
            p2 = rm.new_page()
            p2.on("pageerror", lambda e: errors.append(str(e)))
            p2.goto(base)
            dismiss_boot(p2)
            agree(p2, "RIEN-E2E0-MAST")
            p2.fill("#msg", "Maybe, I guess.")
            p2.get_by_role("button", name="Send").click()
            expect(p2.locator(".counter")).to_have_text("TURN 1")
            # idle follow-up: they went quiet, so RIEN writes again (client waits about 7 s, server floor 4 s)
            expect(p2.locator(".bubble.ai")).to_have_count(2, timeout=30000)
            anim = p2.evaluate("getComputedStyle(document.querySelector('.bubble.ai')).animationName")
            assert anim in ("none", ""), f"bubbles animate under reduced motion: {anim}"
            p2.locator(".exit").click()
            p2.get_by_role("button", name="Show me what happened").click()
            expect(p2.locator(".page-h")).to_have_text("Reveal")
            p2.get_by_role("button", name="Next section").click()
            expect(p2.locator(".rewind .note").last).to_be_visible()
            expect(p2.get_by_role("button", name="Play", exact=True)).to_be_hidden()
            rm.close()
            browser.close()
    except Exception as e:  # noqa: BLE001
        print(f"E2E FAILED: {type(e).__name__}: {e}")
        traceback.print_exc(limit=-3)
        for pg in [x for c in (browser.contexts if "browser" in locals() else []) for x in c.pages]:
            try:
                pg.screenshot(path=str(SHOTS / "0-failed.png"))
                print(f"  failure screenshot: {(SHOTS / '0-failed.png').relative_to(ROOT)}")
            except Exception:  # noqa: BLE001, S110 - best effort
                pass
            break
        return 1
    finally:
        server.should_exit = True
        t.join(timeout=5)
    # The only expected console errors: the single 403 from the deliberate wrong-invite step, and the one rejection we throw
    # on purpose to check the safety net.
    unexpected = [e for e in errors if "403" not in e and "e2e: deliberate" not in e]
    if unexpected or len(errors) > 2:
        print("unexpected browser console/page errors:", *errors, sep="\n  ")
        return 1
    study = [s for s in store.list_sessions() if s.status.value == "STUDY"]
    if not study or any(store.list_turns(s.session_id) for s in study):
        print(f"expected a study-only session with no chat turns, found {len(study)}")
        return 1
    tutor = [e for s in study for e in store.list_events(s.session_id) if e.event_type.value == "TUTOR"]
    if not tutor or any("fallacy" in str(e.payload).lower() or "What is" in str(e.payload) for e in tutor):  # no question text
        print("the tutor should record sizes and topic ids only")
        return 1
    an = [e for s in study for e in store.list_events(s.session_id) if e.event_type.value == "ANALYSIS"]
    if not an or any("Sam" in str(e.payload) or "everyone" in str(e.payload) for e in an):
        print("Analyse should record sizes and labels only, never the chat")
        return 1
    ev = store.list_events(next(iter(store._events)))
    print(f"E2E OK — {len(ev)} events in the first chat; study sessions: {len(study)}; screenshots in {SHOTS.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
