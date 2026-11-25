#!/usr/bin/env python3
"""Open the LIVE site at phone size and walk the path: the agreement, straight into the chat, one message, the flag, the menu,
Exit, the reveal, Study and one question to the tutor. Uses RIEN_CODE or .local/check_code. Saves screenshots to .local/live/ and deletes the chat it made. Costs one
chat turn and one tutor answer.

    PLAYWRIGHT_NODEJS_PATH=$(which node) python scripts/live_ui_check.py
"""

from __future__ import annotations

import contextlib
import os
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

URL = os.environ.get("RIEN_URL", "https://aw5nny7y7h.execute-api.eu-north-1.amazonaws.com").rstrip("/")
OUT = Path(__file__).resolve().parents[1] / ".local" / "live"
_CODE_FILE = Path(__file__).resolve().parents[1] / ".local" / "check_code"  # the checks' own tester code (never committed)
CODE = os.environ.get("RIEN_CODE") or (_CODE_FILE.read_text().strip() if _CODE_FILE.exists() else "")
CHROMIUM = os.environ.get("CHROMIUM", "/inner_container/opt/playwright/chromium-1232/chrome-linux64/chrome")



def skip_intro(pg, timeout=4000):
    """The intro video plays after every boot screen now, not just once per session (2026-11-25: the site is never
    reloaded for a real reason, so every load gets the full sequence); tap SKIP if it shows (headless Chromium may
    lack H.264)."""
    with contextlib.suppress(Exception):  # no intro this time
        pg.locator(".intro-screen .skip").click(timeout=timeout)

def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    with sync_playwright() as p:
        home = tempfile.mkdtemp(prefix="rien-live-")  # same launch settings as scripts/e2e_ui.py
        b = p.chromium.launch(executable_path=CHROMIUM if Path(CHROMIUM).exists() else None,
                              args=["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage", "--no-zygote",
                                    f"--crash-dumps-dir={home}", "--disable-features=Crashpad"],
                              env={"HOME": home, "XDG_CONFIG_HOME": home, "PATH": "/usr/bin:/bin"})
        ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(URL + "/?live-check")
        page.keyboard.press("Space")
        skip_intro(page)
        d = page.get_by_role("dialog", name="User agreement")
        expect(d).to_be_visible()
        page.screenshot(path=str(OUT / "1-agreement.png"))
        d.locator(".eula-scroll").evaluate("e => { e.scrollTop = e.scrollHeight; }")
        d.locator("#eula-ok").check()  # the box appears only at the end
        if d.locator("#code").count():  # the invite code, at the end of the agreement
            d.locator("#code").fill(CODE)
        d.get_by_role("button", name="I AGREE").click()
        expect(page.locator("#msg")).to_be_enabled(timeout=20000)  # straight into the chat: no second screen
        page.fill("#msg", "honestly i think notifications are fine")
        page.get_by_role("button", name="Send").click()
        expect(page.locator(".bubble.ai:not(.typing)")).to_have_count(1, timeout=60000)
        page.screenshot(path=str(OUT / "2-chat.png"))
        token = page.evaluate("sessionStorage.getItem('rien.session')")
        page.locator(".mark").click()
        expect(page.locator(".drawer .item")).to_have_count(4)  # Chat, Reveal, Study, Analyse
        page.screenshot(path=str(OUT / "3-menu.png"))
        page.keyboard.press("Escape")
        page.locator(".exit").click()
        expect(page.locator(".page-h")).to_have_text("Reveal", timeout=30000)
        page.screenshot(path=str(OUT / "4-reveal.png"))
        page.locator(".dots button").last.click()
        expect(page.locator(".page-h")).to_have_text("The end")
        page.get_by_role("button", name="Go to Study").click()
        expect(page.get_by_role("heading", name="Study", exact=True)).to_be_visible()
        page.locator(".ask textarea").fill("How do scammers use urgency?")
        page.locator(".ask").get_by_role("button", name="Ask").click()
        expect(page.locator(".ask .bubble.ai:not(.typing)")).to_have_count(1, timeout=60000)
        answer = page.locator(".ask .bubble.ai").last.inner_text()
        print(f"tutor answered ({len(answer.split())} words): {answer[:140]}")
        page.screenshot(path=str(OUT / "5-study-tutor.png"))
        ctx.close()
        b.close()

    if token:  # delete the chat this check made
        import json
        import urllib.request
        s = json.loads(token)
        req = urllib.request.Request(f"{URL}/v1/sessions/{s['id']}", method="DELETE", headers={"Authorization": f"Bearer {s['token']}"})
        urllib.request.urlopen(req, timeout=20).read()
    if errors:
        print("page errors:", *errors, sep="\n  ")
        return 1
    print(f"live UI OK; screenshots in {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
