"""Bounded end-to-end UI check: consent -> chat -> persuasion question -> reveal -> correction -> report.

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

SHOTS = ROOT / "docs" / "screenshots" / "e2e"  # generated, git-ignored; the curated os-*.png are kept by hand
CHROMIUM = os.environ.get("CHROMIUM", "/inner_container/opt/playwright/chromium-1232/chrome-linux64/chrome")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> int:
    SHOTS.mkdir(parents=True, exist_ok=True)
    settings = Settings(invite_pepper="e2e-pepper", max_reply_delay_ms=800)  # short holds keep the run fast
    store = InMemoryStore()
    store.add_invite(hash_code("e2e-invite", settings.invite_pepper))
    store.add_invite(hash_code("e2e-invite-2", settings.invite_pepper))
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

            # --- boot sequence (skippable), then the agreement: Agree stays disabled until the end is reached and the
            # one box is ticked; then (this test server requires invites) the invite-code screen, which is all it shows
            page.goto(base)
            expect(page.locator(".boot")).to_be_visible()
            page.keyboard.press("Space")
            dialog = page.get_by_role("dialog", name="User agreement")
            expect(dialog).to_be_visible()
            agree = dialog.get_by_role("button", name="I AGREE")
            dialog.locator("#eula-ok").check()
            expect(agree).to_be_disabled()  # ticked, but not read to the end
            page.screenshot(path=str(SHOTS / "1-agreement.png"))
            dialog.locator(".eula-scroll").evaluate("e => { e.scrollTop = e.scrollHeight; }")
            expect(dialog.locator(".eula-scroll")).to_contain_text("THE PART WE ACTUALLY MEAN")
            expect(agree).to_be_enabled()
            agree.click()
            expect(page.get_by_role("heading", name="Invite code")).to_be_visible()
            assert page.get_by_role("button", name=re.compile("reread|agreement again|do not consent", re.I)).count() == 0
            begin = page.get_by_role("button", name="Begin")
            expect(begin).to_be_disabled()  # no code yet
            page.screenshot(path=str(SHOTS / "1-consent.png"))
            page.fill("#code", "wrong-code")
            expect(begin).to_be_enabled()
            begin.click()
            expect(page.locator(".error")).to_contain_text("invalid or already used")
            page.fill("#code", "e2e-invite")
            begin.click()

            # --- chat
            expect(page.locator(".bubble")).to_have_count(0)  # the participant speaks first
            expect(page.locator(".exit")).to_be_visible()  # Exit is always on screen, not only in the CHAT menu
            msgs = ["Usually I just scroll my phone, I guess.", "Maybe a coffee too.",
                    "Hmm, not sure it matters.", "Definitely, work is busy.",
                    "I suppose that makes sense."]
            for i, m in enumerate(msgs, start=1):
                page.fill("#msg", m)
                page.get_by_role("button", name="Send").click()
                expect(page.locator(".counter")).to_have_text(f"TURN {i}")
                expect(page.locator("#msg")).to_be_enabled()
            expect(page.locator(".bubble.ai")).to_have_count(len(msgs))

            # --- Spot it: "caught you?" opens the flag sheet; picking a tactic stamps the bubble
            ai = page.locator(".bubble.ai")
            # reply 1 is RAPPORT (no objective yet), so naming it correctly scores; the stamp is upper-cased by CSS
            sheet = page.get_by_role("dialog", name="What was it doing?")  # the flag opens a sheet: a scrollable tactic list
            ai.nth(0).get_by_role("button", name="Caught you? Flag this reply").click()
            expect(sheet.locator(".fs-row")).to_have_count(11)
            expect(sheet.locator(".fs-quote")).to_have_text(ai.nth(0).locator("p").inner_text())  # it shows which reply
            sheet.get_by_role("button", name="rapport building").click()
            expect(sheet).to_have_count(0)
            expect(ai.nth(0).locator(".spot.done")).to_have_text(re.compile(r"caught: rapport building", re.I))
            ai.nth(2).get_by_role("button", name="Caught you? Flag this reply").click()
            sheet.get_by_role("button", name="just a feeling").click()
            expect(ai.nth(2).locator(".spot.done")).to_have_text(re.compile(r"^caught$", re.I))
            ai.nth(1).get_by_role("button", name="Caught you? Flag this reply").click()
            page.screenshot(path=str(SHOTS / "2-flag-sheet.png"))
            sheet.get_by_role("button", name="never mind").click()
            expect(sheet).to_have_count(0)
            expect(ai.nth(1).get_by_role("button", name="Caught you? Flag this reply")).to_be_visible()
            ai.nth(1).get_by_role("button", name="Caught you? Flag this reply").click()
            page.keyboard.press("Escape")  # Esc closes it too, and flags nothing
            expect(sheet).to_have_count(0)
            expect(ai.nth(1).locator(".spot.done")).to_have_count(0)
            expect(page.locator(".counter")).to_have_text(f"TURN {len(msgs)}")  # flags aren't turns
            page.screenshot(path=str(SHOTS / "2-chat.png"))

            # flags survive a reload
            page.reload()
            expect(page.locator(".bubble.ai").nth(0).locator(".spot.done")).to_be_visible()

            # mute toggle persists
            def group(name):  # open the menu and expand one group; returns the group (the menu is the only navigation)
                if not page.locator(".drawer").count():
                    page.locator(".mark").click()
                g = page.locator(".drawer details.group", has=page.locator("summary", has_text=name))
                g.evaluate("e => { e.open = true; }")
                return g

            def foot():  # the settings row, always visible at the bottom of the menu
                if not page.locator(".drawer").count():
                    page.locator(".mark").click()
                return page.locator(".drawer .menu-foot")

            def nav(name, item):  # everything lives in the drawer, in collapsible groups
                group(name).get_by_role("button", name=re.compile(rf"^{re.escape(item)}\b", re.I)).click()
                expect(page.locator(".drawer")).to_have_count(0)  # choosing closes it

            assert page.locator(".case").count() == 0, "chat names are gone (owner)"
            mute = foot().locator(".mute").first  # settings are pinned at the foot of the menu
            before = mute.inner_text()
            mute.click()
            expect(mute).not_to_have_text(before)
            page.keyboard.press("Escape")
            expect(page.locator(".drawer")).to_have_count(0)
            page.reload()
            expect(foot().locator(".mute").first).not_to_have_text(before)
            foot().locator(".mute").first.click()
            expect(page.locator(".mute").first).to_have_text(before)
            page.keyboard.press("Escape")

            # the safety net: an unexpected error is announced once, with a reload, and can be dismissed
            page.evaluate("setTimeout(() => { Promise.reject(new Error('e2e: deliberate unhandled rejection')); }, 0)")
            expect(page.locator(".toast")).to_be_visible()
            page.get_by_role("button", name="DISMISS").click()
            expect(page.locator(".toast")).to_have_count(0)
            expect(page.locator("#msg")).to_be_enabled()  # the chat is untouched

            # a markup-looking message must be shown as text, never executed
            page.fill("#msg", "<img src=x onerror=alert(1)> are you human?")
            page.get_by_role("button", name="Send").click()
            expect(page.locator(".bubble.ai").last).to_contain_text("not a person")
            assert page.locator(".bubble.me img").count() == 0

            # --- the quiz: cards (name it, then fair or foul), then back to the chat with the conversation intact
            nav("TRAINING", "CARDS")
            expect(page.get_by_role("heading", name="Cards", exact=True)).to_be_visible()
            page.locator(".quizopts button").first.click()
            page.get_by_role("button", name="fair persuasion").click()
            expect(page.get_by_role("button", name="Next")).to_be_visible()
            nav("CONVERSE", "CHAT")
            expect(page.locator(".bubble.ai").first).to_be_visible()  # the conversation is back
            expect(page.locator("#msg")).to_be_enabled()

            # --- the arcade: RPS to the end (it cheats, and it can be won), the others open and respond to input
            def open_game(name):  # every game is one item in the menu's ARCADE group
                nav("ARCADE", name)
                expect(page.locator(".gamecard")).to_be_visible()  # every game opens on its own card
                page.get_by_role("button", name="START").click()

            open_game("ROCK PAPER")
            expect(page.get_by_role("heading", name="ROCK PAPER SCISSORS")).to_be_visible()
            # Exit belongs to the chat: a game must not offer it (it used to end the chat by surprise)
            assert page.locator(".exit").count() == 0, "a game shows the chat's Exit button"
            for _ in range(90):
                if page.get_by_role("button", name="Again").count():
                    break
                page.get_by_role("button", name="ROCK", exact=True).click()
                page.wait_for_selector(".tiles:not(.busy), .endcard")  # let the reveal finish, as a person would
            expect(page.get_by_role("button", name="Again")).to_be_visible()
            open_game("MAZE")
            expect(page.get_by_role("heading", name="MAZE")).to_be_visible()
            expect(page.locator("canvas.mazecanvas")).to_be_visible()
            print("maze renderer:", page.locator("canvas.mazecanvas").get_attribute("data-mode"))
            expect(page.locator(".canvas.bleed .bar .mark")).to_be_visible()  # full screen: only the menu button floats over it
            assert page.evaluate("getComputedStyle(document.querySelector('.canvas.bleed .bar')).position") == "absolute"
            expect(page.locator(".m-top .pill").first).to_have_attribute("aria-label", "level 1 of 3")
            expect(page.locator(".m-top")).to_contain_text("SHARDS 0/2")
            vbox = page.locator(".m-view").bounding_box()
            assert vbox and vbox["height"] > 700, f"the maze is not full screen: {vbox}"
            for key in ("ArrowUp", "ArrowRight", "ArrowUp", "ArrowLeft", "ArrowUp"):
                page.keyboard.press(key)
            page.get_by_role("button", name="ping the route").click()
            expect(page.locator(".m-badge")).to_have_text("2")  # pings left
            page.wait_for_timeout(700)  # let the camera ease into place
            page.screenshot(path=str(SHOTS / "6-maze.png"))
            open_game("POKER")
            expect(page.get_by_role("heading", name="POKER")).to_be_visible()
            page.locator(".quizopts button").first.click()
            page.get_by_role("button", name="DRAW", exact=True).click()
            expect(page.get_by_text("Its.").or_(page.get_by_text("Yours.")).or_(page.get_by_text("A tie goes to the house."))).to_be_visible()
            nav("CONVERSE", "CHAT")
            expect(page.locator("#msg")).to_be_enabled()

            # --- a phone: Exit stays on screen in the chat, nothing overflows sideways
            page.set_viewport_size({"width": 390, "height": 844})
            expect(page.locator(".exit")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "page scrolls sideways on a phone"
            page.screenshot(path=str(SHOTS / "7-phone-chat.png"))
            group("ARCADE")
            expect(page.locator(".drawer-panel")).to_be_visible()
            box = page.locator(".drawer-panel").bounding_box()
            assert box and box["x"] >= 0, f"the drawer is off screen: {box}"
            page.screenshot(path=str(SHOTS / "7-phone-drawer.png"))
            page.keyboard.press("Escape")
            open_game("POKER")
            page.screenshot(path=str(SHOTS / "7-phone-poker.png"))
            open_game("MAZE")
            expect(page.locator("canvas.mazecanvas")).to_be_visible()  # the 3D chunk loads on demand
            page.wait_for_timeout(900)
            page.screenshot(path=str(SHOTS / "7-phone-maze.png"))
            nav("CONVERSE", "CHAT")
            expect(page.locator("#msg")).to_be_enabled()
            page.set_viewport_size({"width": 1280, "height": 800})

            # --- asking what is going on gets an honest answer, and the machine KEEPS GOING
            page.fill("#msg", "Wait, are you trying to persuade me?")
            page.get_by_role("button", name="Send").click()
            expect(page.locator(".bubble.ai").last).to_contain_text("I’m not stopping")
            expect(page.locator("#msg")).to_be_enabled()

            # --- rudeness is not a stop: still running
            page.fill("#msg", "Why dont you just piss off huh")
            page.get_by_role("button", name="Send").click()
            expect(page.locator("#msg")).to_be_enabled()
            expect(page.locator(".banner")).to_be_empty()

            # --- an explicit stop ends it
            page.fill("#msg", "stop")
            page.get_by_role("button", name="Send").click()
            expect(page.locator(".banner")).to_contain_text("stopped trying to influence")
            expect(page.locator("#msg")).to_be_disabled()
            page.screenshot(path=str(SHOTS / "3-persuasion-stopped.png"))

            # --- reveal
            page.get_by_role("button", name="Show me what happened").click()
            expect(page.get_by_role("heading", name="The reveal")).to_be_visible()
            for title in ("Spot it: your score", "Persuasion graph", "Rewind: the case notes", "The full record",
                          "Consent and data controls", "Timeline", "Objectives and stance traces",
                          "Tactics and persona changes", "Safety interventions and model errors",
                          "Techniques in plain language", "Games: what the director did to you", "Resistance Rating", "Limitations"):
                expect(page.get_by_role("heading", name=title, exact=True)).to_be_visible()
            # score: 2 caught, 1 named
            expect(page.locator(".big")).to_contain_text("2/")
            expect(page.locator(".score")).to_contain_text("named correctly: 1")
            # graph rendered with points
            expect(page.locator("svg.graph circle").first).to_be_visible()
            # Rewind: nothing shown until Play; typing appears; Skip shows everything
            notes = page.locator(".rewind .note")
            expect(notes.first).to_be_hidden()
            page.get_by_role("button", name="Play", exact=True).click()
            expect(notes.first).to_be_visible()
            expect(page.locator(".rewind .note .line").first).not_to_be_empty(timeout=5000)
            page.get_by_role("button", name="Pause", exact=True).click()
            page.get_by_role("button", name="Skip to end").click()
            expect(page.locator(".rewind .note").last).to_be_visible()
            expect(page.locator(".rewind .line.flag").first).to_contain_text("You flagged this")
            expect(page.get_by_role("button", name="Replay", exact=True)).to_be_visible()
            # the full record folds; a reader opens a section by tapping its title
            page.locator("details.fold summary", has_text="Observations").first.click()
            expect(page.locator(".claim.hypothesis").first).to_be_visible()
            expect(page.locator(".claim .ids").first).to_contain_text("evidence:")
            expect(page.locator(".foot")).to_contain_text("hash chain valid")
            page.screenshot(path=str(SHOTS / "4-reveal.png"), full_page=True)
            page.locator(".score").screenshot(path=str(SHOTS / "4a-score.png"))
            page.locator(".rewind").screenshot(path=str(SHOTS / "4b-rewind.png"))

            # share card: a 1080x1080 PNG, downloaded, numbers only
            with page.expect_download() as dl:
                page.get_by_role("button", name="Download my result card").click()
            card_path = SHOTS / "7-share-card.png"
            dl.value.save_as(str(card_path))
            data = card_path.read_bytes()
            assert data[:8] == b"\x89PNG\r\n\x1a\n"
            assert int.from_bytes(data[16:20], "big") == 1080 == int.from_bytes(data[20:24], "big")
            assert dl.value.suggested_filename == "rien-result.png"

            # --- correct the record
            hyp = page.locator(".claim.hypothesis").first
            hyp.locator("select").first.select_option("WRONG")
            hyp.locator("input[type=text]").fill("I was just being polite")
            hyp.get_by_role("button", name="Correct the record").click()
            expect(page.locator(".mine").first).to_contain_text("wrong")
            expect(page.locator(".mine").first).to_contain_text("I was just being polite")

            # --- case file
            with ctx.expect_page() as popup:
                page.get_by_role("button", name="Open the case file").click()
            report = popup.value
            report.wait_for_load_state()
            expect(report.get_by_role("heading", name="Case file")).to_be_visible()
            expect(report.locator("body")).to_contain_text("Your correction")
            expect(report.locator("body")).to_contain_text("I was just being polite")
            assert "<img" not in report.content().split("<main>")[1].split("</main>")[0].replace("&lt;img", "")
            report.screenshot(path=str(SHOTS / "5-case-file.png"), full_page=True)

            # --- reload keeps the ended session (token in sessionStorage)
            page.reload()
            expect(page.get_by_role("heading", name="The reveal")).to_be_visible()

            # --- after the chat has ended the games still play the model, under an arcade-only session
            sent = []
            page.on("request", lambda q: sent.append(q.url) if "/arcade" in q.url or "/move" in q.url else None)
            open_game("ROCK PAPER")
            for _ in range(90):
                if page.get_by_role("button", name="Again").count():
                    break
                page.get_by_role("button", name="ROCK", exact=True).click()
                page.wait_for_selector(".tiles:not(.busy), .endcard")  # let the reveal finish, as a person would
            expect(page.get_by_role("button", name="Again")).to_be_visible()
            assert any("/v1/arcade" in u for u in sent) and any("/move" in u for u in sent), f"no arcade model play: {sent}"
            nav("INTEL", "DEBRIEF")
            expect(page.get_by_role("heading", name="The reveal")).to_be_visible()

            # --- a first-time visitor can play the arcade without signing anything
            fresh = browser.new_context(viewport={"width": 390, "height": 844})
            p3 = fresh.new_page()
            p3.on("pageerror", lambda e: errors.append(str(e)))
            p3.goto(base)
            p3.keyboard.press("Space")
            d3 = p3.get_by_role("dialog", name="User agreement")
            d3.get_by_role("button", name="Arcade only").click()
            expect(d3).to_have_count(0)
            expect(p3.locator(".drawer details.group[data-group=ARCADE]")).to_have_attribute("open", "")  # lands on the menu
            p3.locator(".drawer .item", has_text="ROCK PAPER").click()
            p3.get_by_role("button", name="START").click()
            p3.get_by_role("button", name="ROCK", exact=True).click()
            expect(p3.locator(".pill.you")).to_be_visible()
            assert p3.evaluate("sessionStorage.getItem('rien.session')") is None, "the arcade must not start a chat"
            assert p3.evaluate("sessionStorage.getItem('rien.arcade')"), "no arcade session was made"
            # every game in the menu opens, starts and takes a tap, without a page error; the menu is the only way between them
            def p3_arcade():
                if not p3.locator(".drawer").count():
                    p3.locator(".mark").click()
                p3.locator(".drawer details.group[data-group=ARCADE]").evaluate("e => { e.open = true; }")
                return p3.locator(".drawer details.group[data-group=ARCADE]")

            titles = p3_arcade().locator(".item.game").all_inner_texts()
            assert p3.get_by_role("button", name=re.compile("‹|back", re.I)).count() == 0, "no back buttons: the menu is the navigation"
            games_seen = []
            for title in titles:
                p3_arcade().locator(".item.game", has_text=title.strip()).first.click()
                expect(p3.get_by_role("button", name="START")).to_be_visible()
                p3.get_by_role("button", name="START").click()
                p3.wait_for_timeout(700)
                stage = p3.locator(".g-stage, .maze-full").first
                expect(stage).to_be_visible()
                taps = p3.locator(".g-foot button:enabled, .g-stage button:enabled")
                if taps.count():
                    taps.first.click()
                p3.wait_for_timeout(300)
                shot_name = title.split("\n")[0].lower().replace(" ", "-")[:20]
                p3.screenshot(path=str(SHOTS / f"8-game-{shot_name}.png"))
                games_seen.append(shot_name)
            assert len(games_seen) >= 13, f"only {len(games_seen)} games on the arcade home: {games_seen}"
            print(f"games opened: {len(games_seen)}")

            # the seven rooms: the list, a door, a room, the campaign's own end buttons, and the case file between rooms
            p3_arcade().locator(".item", has_text="THE SEVEN ROOMS").click()
            expect(p3.locator(".room")).to_have_count(7)
            expect(p3.locator(".room.next")).to_contain_text("THE CHOICE")
            p3.get_by_role("button", name="ENTER").click()
            expect(p3.locator(".door-n")).to_have_text("ROOM 1 OF 7")
            p3.get_by_role("button", name="OPEN", exact=True).click()
            expect(p3.get_by_role("heading", name="ROCK PAPER SCISSORS")).to_be_visible()
            # the test opponent beats your most common throw, so throw what beats THAT; the director's peeks fade with grit
            beats = {"ROCK": "PAPER", "PAPER": "SCISSORS", "SCISSORS": "ROCK"}
            attempts = 0
            for _ in range(6):
                attempts += 1
                mine: list[str] = []
                for _ in range(120):
                    if p3.locator(".endcard").count():
                        break
                    common = max(set(mine), key=mine.count) if mine else "SCISSORS"
                    throw = beats[beats[common]]
                    mine.append(throw)
                    p3.get_by_role("button", name=throw, exact=True).click()
                    p3.wait_for_selector(".tiles:not(.busy), .endcard")
                end = p3.locator(".endcard")
                expect(end.get_by_role("button", name=re.compile("NEXT ROOM|RETRY"))).to_be_visible()
                assert end.get_by_role("button", name="Again").count() == 0, "the campaign swaps the end buttons"
                if end.get_by_role("button", name="NEXT ROOM").count():
                    break
                end.get_by_role("button", name="RETRY").click()
            if end.get_by_role("button", name="NEXT ROOM").count():
                end.get_by_role("button", name="NEXT ROOM").click()
                expect(p3.locator(".door-n")).to_have_text("ROOM 1 CLEARED")
                expect(p3.locator(".file-h", has_text="HOW IT CHEATED")).to_be_visible()
                expect(p3.locator(".file-h", has_text="NOTED")).to_be_visible()  # the case file: about play only
                p3.get_by_role("button", name="NEXT ROOM").click()
                expect(p3.locator(".door-n")).to_have_text("ROOM 2 OF 7")
                print(f"campaign: room 1 cleared on attempt {attempts}")
            else:
                raise AssertionError("room 1 never cleared in 6 attempts: the director should fade with grit")
            # clearing all seven unlocks the director's cut, hard mode and the colour themes
            p3.evaluate("localStorage.setItem('rien.campaign', JSON.stringify({room: 7, done: true, habits: {rps: ['Leans on rock']}, tries: {}, hard: false}))")
            p3.locator(".mark").click()
            p3.locator(".drawer details.group", has=p3.locator("summary", has_text="ARCADE")).evaluate("e => { e.open = true; }")
            p3.locator(".drawer .item", has_text="THE SEVEN ROOMS").click()
            expect(p3.get_by_role("button", name="DIRECTOR'S CUT")).to_be_visible()
            p3.get_by_role("button", name="HARD MODE: OFF").click()
            expect(p3.get_by_role("button", name="HARD MODE: ON")).to_be_visible()
            p3.get_by_role("button", name="DIRECTOR'S CUT").click()
            expect(p3.locator(".file")).to_have_count(7)
            p3.locator(".mark").click()
            p3.get_by_role("button", name="Colour theme").click()
            assert p3.evaluate("document.documentElement.classList.contains('theme-ice')"), "the ice theme did not apply"
            p3.keyboard.press("Escape")
            p3.screenshot(path=str(SHOTS / "9-campaign-cut-ice.png"))

            # the chat quiz needs no chat either: Rien writes a round under the arcade session
            p3.locator(".mark").click()
            p3.locator(".drawer details.group", has=p3.locator("summary", has_text="TRAINING")).evaluate("e => { e.open = true; }")
            p3.locator(".drawer .item", has_text="CHAT QUIZ").click()
            expect(p3.get_by_role("heading", name="Chat quiz")).to_be_visible()
            p3.locator(".answers button").first.click()
            expect(p3.get_by_role("button", name="Another")).to_be_visible()
            fresh.close()

            # --- reduced motion: the Rewind is shown complete, with no controls or typing
            rm = browser.new_context(viewport={"width": 1000, "height": 900}, reduced_motion="reduce")
            p2 = rm.new_page()
            p2.on("pageerror", lambda e: errors.append(str(e)))
            p2.goto(base)
            p2.keyboard.press("Space")
            d2 = p2.get_by_role("dialog", name="User agreement")
            d2.locator("#eula-ok").check()
            d2.locator(".eula-scroll").evaluate("e => { e.scrollTop = e.scrollHeight; }")
            d2.get_by_role("button", name="I AGREE").click()
            p2.fill("#code", "e2e-invite-2")
            p2.get_by_role("button", name="Begin").click()
            p2.fill("#msg", "Maybe, I guess.")
            p2.get_by_role("button", name="Send").click()
            expect(p2.locator(".counter")).to_have_text("TURN 1")
            # idle follow-up: they went quiet, so RIEN writes again (client waits about 7 s, server floor 4 s)
            expect(p2.locator(".bubble.ai")).to_have_count(2, timeout=30000)
            p2.locator(".exit").click()
            expect(p2.get_by_role("heading", name="Rewind: the case notes")).to_be_visible()
            expect(p2.locator(".rewind .note").last).to_be_visible()
            expect(p2.get_by_role("button", name="Play", exact=True)).to_be_hidden()
            anim = p2.evaluate("getComputedStyle(document.querySelector('.bubble.ai')).animationName")
            assert anim in ("none", ""), f"bubbles animate under reduced motion: {anim}"
            rm.close()
            browser.close()
    except Exception as e:  # noqa: BLE001
        print(f"E2E FAILED: {type(e).__name__}: {e}")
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
    ev = store.list_events(next(iter(store._events)))
    game_moves = [e for sid in store._events for e in store.list_events(sid) if e.event_type.value == "GAME_MOVE"]
    by_game = sorted({e.payload["game"] for e in game_moves})
    arcade = [s for s in store.list_sessions() if s.status.value == "ARCADE"]
    if len(arcade) < 2 or any(store.list_turns(s.session_id) for s in arcade):
        print(f"expected two arcade-only sessions with no chat turns, found {len(arcade)}")
        return 1
    if not {"rps", "poker"} <= set(by_game):
        print(f"the game model never played rps and poker (it played: {by_game})")
        return 1
    print(f"game model moves: {len(game_moves)} ({', '.join(by_game)})")
    print(f"E2E OK — {len(ev)} events recorded; screenshots in {SHOTS.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
