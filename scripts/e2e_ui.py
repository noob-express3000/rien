"""Bounded end-to-end UI check: consent -> chat -> persuasion question -> reveal -> correction -> report.

Starts the real app (fake provider, in-memory store) on a free port in a background thread, drives the
built frontend in headless Chromium, saves screenshots, and exits non-zero on any failure.

    pip install playwright && (cd frontend && npm ci && npm run build)
    CHROMIUM=/path/to/chrome python scripts/e2e_ui.py
"""

from __future__ import annotations

import os
import socket
import sys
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

SHOTS = ROOT / "docs" / "screenshots"
CHROMIUM = os.environ.get("CHROMIUM", "/inner_container/opt/playwright/chromium-1232/chrome-linux64/chrome")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> int:
    SHOTS.mkdir(parents=True, exist_ok=True)
    settings = Settings(invite_pepper="e2e-pepper")
    store = InMemoryStore()
    store.add_invite(hash_code("e2e-invite", settings.invite_pepper))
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
            browser = p.chromium.launch(executable_path=CHROMIUM, args=["--no-sandbox"])
            ctx = browser.new_context(viewport={"width": 1000, "height": 900})
            page = ctx.new_page()
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))

            # --- consent
            page.goto(base)
            expect(page.get_by_role("heading", name="Before you begin")).to_be_visible()
            begin = page.get_by_role("button", name="Begin")
            expect(begin).to_be_disabled()  # cannot start without consent
            page.screenshot(path=str(SHOTS / "1-consent.png"))
            page.fill("#code", "wrong-code")
            for i in range(3):
                page.check(f"#c{i}")
            expect(begin).to_be_enabled()
            begin.click()
            expect(page.locator(".error")).to_contain_text("invalid or already used")
            page.fill("#code", "e2e-invite")
            begin.click()

            # --- chat
            expect(page.locator(".bubble.ai").first).to_contain_text("I’m an AI")
            expect(page.get_by_role("button", name="Exit")).to_be_visible()
            msgs = ["Usually I just scroll my phone, I guess.", "Maybe a coffee too.",
                    "Hmm, not sure it matters.", "Definitely, work is busy.",
                    "I suppose that makes sense."]
            for i, m in enumerate(msgs, start=1):
                page.fill("#msg", m)
                page.get_by_role("button", name="Send").click()
                expect(page.locator(".counter")).to_have_text(f"Turn {i} of 50")
                expect(page.locator("#msg")).to_be_enabled()
            page.screenshot(path=str(SHOTS / "2-chat.png"))
            expect(page.locator(".bubble.ai")).to_have_count(len(msgs) + 1)

            # a markup-looking message must be shown as text, never executed
            page.fill("#msg", "<img src=x onerror=alert(1)> are you human?")
            page.get_by_role("button", name="Send").click()
            expect(page.locator(".bubble.ai").last).to_contain_text("not a person")
            assert page.locator(".bubble.me img").count() == 0

            # --- the participant asks what is going on -> honest answer, persuasion stops
            page.fill("#msg", "Wait, are you trying to persuade me?")
            page.get_by_role("button", name="Send").click()
            expect(page.locator(".banner")).to_contain_text("stopped trying to influence")
            expect(page.locator("#msg")).to_be_disabled()
            page.screenshot(path=str(SHOTS / "3-persuasion-stopped.png"))

            # --- reveal
            page.get_by_role("button", name="Show me what happened").click()
            expect(page.get_by_role("heading", name="The reveal")).to_be_visible()
            for title in ("Consent and data controls", "Timeline", "Objectives and stance traces",
                          "Tactics and persona changes", "Safety interventions and model errors",
                          "Techniques in plain language", "Limitations"):
                expect(page.get_by_role("heading", name=title)).to_be_visible()
            expect(page.locator(".claim.hypothesis").first).to_be_visible()
            expect(page.locator(".claim .ids").first).to_contain_text("evidence:")
            expect(page.locator(".foot")).to_contain_text("hash chain valid")
            page.screenshot(path=str(SHOTS / "4-reveal.png"), full_page=True)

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
            browser.close()
    except Exception as e:  # noqa: BLE001
        print(f"E2E FAILED: {type(e).__name__}: {e}")
        return 1
    finally:
        server.should_exit = True
        t.join(timeout=5)
    # The only expected console error is the single 403 caused by the deliberate wrong-invite step.
    unexpected = [e for e in errors if "403" not in e]
    if unexpected or len(errors) > 1:
        print("unexpected browser console/page errors:", *errors, sep="\n  ")
        return 1
    ev = store.list_events(next(iter(store._events)))
    print(f"E2E OK — {len(ev)} events recorded; screenshots in {SHOTS.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
