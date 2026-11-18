#!/usr/bin/env python3
"""Screenshot every section at phone size against a local app (fake model, open access): chat, each training mode, each game
(intro, play, end), and the reveal. For design review; it asserts little. Output: .local/tour/*.png

    PLAYWRIGHT_NODEJS_PATH=$(which node) python scripts/phone_tour.py
"""

from __future__ import annotations

import os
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
from app.store import InMemoryStore  # noqa: E402
from e2e_ui import CHROMIUM, free_port  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = ROOT / ".local" / "tour"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    app = create_app(Settings(invite_pepper="tour", require_invite=False, max_reply_delay_ms=300), InMemoryStore(), FakeProvider())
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
        page = b.new_context(viewport={"width": 390, "height": 844}).new_page()
        shot = lambda name: page.screenshot(path=str(OUT / f"{name}.png"))  # noqa: E731

        def nav(group: str, item: str) -> None:
            page.locator(".mark").click()
            page.locator(".drawer details.group", has=page.locator("summary", has_text=group)).evaluate("e => { e.open = true; }")
            page.locator(".drawer .item", has_text=item).first.click()
            page.wait_for_timeout(500)

        page.goto(base)
        page.keyboard.press("Space")
        d = page.get_by_role("dialog", name="User agreement")
        d.locator("#eula-ok").check()
        d.locator(".eula-scroll").evaluate("e => { e.scrollTop = e.scrollHeight; }")
        d.get_by_role("button", name="I AGREE").click()
        for msg in ("i think notifications are fine", "not really", "maybe"):
            page.fill("#msg", msg)
            page.get_by_role("button", name="Send").click()
            page.wait_for_timeout(900)
        shot("00-chat")
        page.locator(".bubble.ai").last.get_by_role("button", name="Caught you? Flag this reply").click()
        page.wait_for_timeout(400)
        shot("01-flag-sheet")
        page.locator(".fs-list").evaluate("e => { e.scrollTop = e.scrollHeight; }")
        shot("02-flag-sheet-scrolled")
        page.get_by_role("button", name="never mind").click()
        for item, name in (("CHAT QUIZ", "10-quiz-chat"), ("CARDS", "11-quiz-cards"), ("STUDY", "12-quiz-study")):
            nav("TRAINING", item)
            page.wait_for_timeout(800)
            shot(name)
        page.locator(".quizopts button").first.click() if page.locator(".quizopts button").count() else None
        for game in ("ROCK PAPER", "POKER", "MAZE"):
            nav("ARCADE", game)
            shot(f"2{'RPM'.index(game[0])}-{game.lower()}-intro")
            page.get_by_role("button", name="START").click()
            page.wait_for_timeout(1500)
            if game == "ROCK PAPER":
                for _ in range(4):
                    page.get_by_role("button", name="ROCK", exact=True).click()
                    page.wait_for_timeout(200)
            if game == "POKER":
                page.locator(".pcard").first.click()
            if game == "MAZE":
                for k in ("ArrowUp", "ArrowUp", "ArrowRight", "ArrowUp"):
                    page.keyboard.press(k)
                page.get_by_role("button", name="ping the route").click()
                page.wait_for_timeout(900)
            shot(f"2{'RPM'.index(game[0])}-{game.lower()}-play")

        page.locator(".mark").click()
        shot("30-drawer")
        page.keyboard.press("Escape")
        nav("CONVERSE", "CHAT")
        page.locator(".exit").click()
        page.wait_for_timeout(1500)
        shot("40-reveal-top")
        page.mouse.wheel(0, 1600)
        page.wait_for_timeout(300)
        shot("41-reveal-mid")
        page.mouse.wheel(0, 3000)
        page.wait_for_timeout(300)
        shot("42-reveal-low")
        b.close()
    server.should_exit = True
    print(f"tour saved in {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
