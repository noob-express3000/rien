#!/usr/bin/env python3
"""Open the LIVE site at phone size and walk the first minute: agreement, straight into the chat, one message, the drawer,
the arcade without signing. Saves screenshots to .local/live/ and deletes the chat it made. Costs one model turn.

    PLAYWRIGHT_NODEJS_PATH=$(which node) python scripts/live_ui_check.py
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

URL = os.environ.get("RIEN_URL", "https://aw5nny7y7h.execute-api.eu-north-1.amazonaws.com").rstrip("/")
OUT = Path(__file__).resolve().parents[1] / ".local" / "live"
CHROMIUM = os.environ.get("CHROMIUM", "/inner_container/opt/playwright/chromium-1232/chrome-linux64/chrome")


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
        d = page.get_by_role("dialog", name="User agreement")
        expect(d).to_be_visible()
        page.screenshot(path=str(OUT / "1-agreement.png"))
        d.locator("#eula-ok").check()
        d.locator(".eula-scroll").evaluate("e => { e.scrollTop = e.scrollHeight; }")
        d.get_by_role("button", name="I AGREE").click()
        expect(page.locator("#msg")).to_be_enabled(timeout=20000)  # straight into the chat: no second screen
        page.fill("#msg", "honestly i think notifications are fine")
        page.get_by_role("button", name="Send").click()
        expect(page.locator(".bubble.ai:not(.typing)")).to_have_count(1, timeout=60000)
        page.screenshot(path=str(OUT / "2-chat.png"))
        page.locator(".mark").click()
        page.screenshot(path=str(OUT / "3-drawer.png"))
        page.keyboard.press("Escape")
        token = page.evaluate("sessionStorage.getItem('rien.session')")
        ctx.close()

        # a stranger who will not sign: the arcade still works
        c2 = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        p2 = c2.new_page()
        p2.on("pageerror", lambda e: errors.append(str(e)))
        p2.goto(URL + "/?live-check")
        p2.keyboard.press("Space")
        p2.get_by_role("dialog", name="User agreement").get_by_role("button", name="Arcade only").click()
        p2.locator(".picker button", has_text="ROCK PAPER").click()
        p2.get_by_role("button", name="START").click()
        p2.get_by_role("button", name="ROCK", exact=True).click()
        p2.wait_for_timeout(1500)
        p2.screenshot(path=str(OUT / "4-arcade-unsigned.png"))
        c2.close()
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
