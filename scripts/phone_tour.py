#!/usr/bin/env python3
"""Screenshot every screen of the path against a local app (fake model, open access), at phone size and on a desktop: the
agreement (top and end), the chat, the flag, the menu, a question, keys, each reveal page, Study (library, cards, quiz, tutor).
For design review; it asserts little. Output: .local/tour/<size>-*.png

    PLAYWRIGHT_NODEJS_PATH=$(which node) python scripts/phone_tour.py
"""

from __future__ import annotations

import contextlib
import os
import re
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))
os.environ.setdefault("FRONTEND_DIR", str(ROOT / "frontend" / "dist"))

import uvicorn  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.providers import FakeProvider  # noqa: E402
from app.store import InMemoryStore, hash_code  # noqa: E402
from e2e_ui import CHROMIUM, free_port  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = ROOT / ".local" / "tour"



def skip_intro(pg, timeout=4000):
    """The intro video plays once per session after the boot screen; tap SKIP if it shows (headless Chromium may lack H.264)."""
    with contextlib.suppress(Exception):  # no intro this time
        pg.locator(".intro-screen .skip").click(timeout=timeout)

def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    store = InMemoryStore()
    store.add_pass(hash_code("RIEN-TOUR-PASS", "tour"), "master")
    v2 = os.environ.get("TOUR_ENGINE") == "v2"  # TOUR_ENGINE=v2: engine v2, so the reveal has its three extra pages
    app = create_app(Settings(invite_pepper="tour", max_reply_delay_ms=300, engine="v2" if v2 else "v1", async_turns=v2),
                     store, FakeProvider())
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    base = f"http://127.0.0.1:{port}"
    home = tempfile.mkdtemp(prefix="rien-tour-")
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROMIUM, args=["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage", "--no-zygote",
                              f"--crash-dumps-dir={home}", "--disable-features=Crashpad"],
                              env={"HOME": home, "XDG_CONFIG_HOME": home, "PATH": "/usr/bin:/bin"})
        for size, (w, h) in (("phone", (390, 844)), ("desk", (1280, 800))):
            page = b.new_context(viewport={"width": w, "height": h}).new_page()
            shot = lambda name, pg=page, sz=size: pg.screenshot(path=str(OUT / f"{sz}-{name}.png"))  # noqa: E731
            page.goto(base)
            page.keyboard.press("Space")
            with contextlib.suppress(Exception):  # the intro, three seconds in
                page.locator(".intro-screen").wait_for(timeout=3000)
                page.wait_for_timeout(3000)
                shot("00-intro")
            skip_intro(page)
            d = page.get_by_role("dialog", name="User agreement")
            d.wait_for()
            shot("01-agreement-top")
            d.locator(".eula-scroll").evaluate("e => { e.scrollTop = e.scrollHeight; }")
            page.wait_for_timeout(400)
            shot("02-agreement-end")
            d.locator("#eula-ok").check()
            d.locator("#code").fill("RIEN-TOUR-PASS")
            shot("03-agreement-code")
            d.get_by_role("button", name="I AGREE").click()
            page.wait_for_selector("#msg")
            for m in ("I think notifications are fine", "Maybe, I guess.", "Hmm, not sure it matters.", "Work is busy."):
                page.fill("#msg", m)
                page.get_by_role("button", name="Send").click()
                page.locator("#msg:not([disabled])").wait_for()
            page.fill("#msg", "a longer message that keeps going\nonto a second line\nand a third")
            page.locator("#msg").dispatch_event("input")
            shot("10-chat")
            page.fill("#msg", "")
            page.locator("#msg").dispatch_event("input")
            page.locator(".bubble.ai").nth(1).get_by_role("button", name="Caught you? Flag this reply").click()
            page.wait_for_timeout(300)
            shot("11-flag")
            page.get_by_role("button", name="rapport building").click()
            page.locator(".mark").click()
            page.wait_for_timeout(200)
            shot("12-menu")
            page.locator(".drawer .item", has_text="The reveal").click()
            page.wait_for_timeout(200)
            shot("13-ask")
            page.get_by_role("alertdialog").get_by_role("button", name="Stay").click()
            page.keyboard.press("F1")
            shot("14-keys")
            page.keyboard.press("Escape")
            page.locator(".exit").click()
            page.locator(".page-h").wait_for()
            page.wait_for_timeout(1200)
            n = page.locator(".dots button").count()
            for i in range(n):
                page.locator(".dots button").nth(i).click()
                page.wait_for_timeout(250)
                if i == 1:  # the rewind: show it complete
                    page.get_by_role("button", name="Skip to end").click()
                    page.wait_for_timeout(200)
                shot(f"2{i:01d}-reveal" if i < 10 else f"3{i - 10}-reveal")
            page.get_by_role("button", name="Go to Study").click()
            page.wait_for_timeout(400)
            shot("40-study-library")
            page.locator(".lesson-row").first.click()
            shot("41-study-topic")
            page.locator(".ask textarea").fill("How do scammers use urgency?")
            page.locator(".ask").get_by_role("button", name="Ask").click()
            page.wait_for_timeout(900)
            shot("42-study-tutor")
            page.get_by_role("tab", name="Practice").click()
            page.wait_for_timeout(300)
            shot("43-study-cards")
            page.get_by_role("button", name="Or try one RIEN writes just for you").click()
            page.wait_for_timeout(900)
            shot("44-study-quiz")
            page.locator(".mark").click()
            page.locator(".drawer-panel").get_by_role("button", name=re.compile(r"^Analyse", re.I)).click()
            page.fill("#analyse-text", "Sam: everyone is going, you'll be the only one left out\nAlex: I'm not sure\n"
                      "Sam: after all I did for you, it's today only\nAlex: fine")
            shot("50-analyse")
            page.locator(".an").get_by_role("button", name="Analyse", exact=True).click()
            page.locator(".an-find").first.wait_for()
            page.wait_for_timeout(700)
            shot("51-analyse-found")
            rows = []
            for i in range(1000):
                if i % 97 == 13:
                    rows.append(f"Jordan: everyone from the team is going, number {i}, you'll be the only one not there")
                elif i % 89 == 40:
                    rows.append(f"Jordan: after everything I did for you, message {i}, honestly")
                elif i % 71 == 5:
                    rows.append(f"Jordan: i'll ask again, line {i}: are you coming or not")
                else:
                    rows.append(f"Mia: sure, sounds fine, see you around {i % 12} o'clock" if i % 2 else f"Jordan: did you see the plans, number {i}")
            page.fill("#analyse-text", "\n".join(rows))
            page.locator(".an").get_by_role("button", name="Analyse", exact=True).click()
            page.get_by_role("heading", name="Who used what").wait_for(timeout=30000)
            for name, tag in (("What it found", "53-analyse-long-top"), ("Who used what", "54-analyse-long-who"),
                              ("Every moment", "55-analyse-long-list")):
                page.locator(".an-out h3", has_text=name).first.evaluate("e => e.scrollIntoView({block: 'start'})")
                page.wait_for_timeout(300)
                shot(tag)
            page.context.close()
        b.close()
    server.should_exit = True
    print(f"tour saved in {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
