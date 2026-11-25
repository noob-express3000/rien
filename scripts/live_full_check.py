#!/usr/bin/env python3
"""The whole live site, end to end, with the real models, in a real browser: what a tester would do in ten minutes.

Agreement and invite code (a wrong one first), a chat with a dare and a flag, the theme picker, Exit, every reveal page, Study (a
lesson, the tutor, a live quiz round), Analyse (paste and .txt), then a second chat that writes in another language and says it
is not okay. Phone size, then desktop. Screenshots and a timing log go to .local/live-full/. About $0.30 of model calls.

    PLAYWRIGHT_NODEJS_PATH=$(which node) python scripts/live_full_check.py
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = os.environ.get("RIEN_URL", "https://aw5nny7y7h.execute-api.eu-north-1.amazonaws.com").rstrip("/")
OUT = ROOT / ".local" / "live-full"
_CODE_FILE = ROOT / ".local" / "check_code"
CODE = os.environ.get("RIEN_CODE") or (_CODE_FILE.read_text().strip() if _CODE_FILE.exists() else "")
CHROMIUM = os.environ.get("CHROMIUM", "/inner_container/opt/playwright/chromium-1232/chrome-linux64/chrome")
sys.path.insert(0, str(ROOT / "backend"))
from app import safety  # noqa: E402

LOG: list[dict] = []
ISSUES: list[str] = []



def skip_intro(pg, timeout=4000):
    """The intro video plays after every boot screen now, not just once per session (2026-11-25: the site is never
    reloaded for a real reason, so every load gets the full sequence); tap SKIP if it shows (headless Chromium may
    lack H.264)."""
    with contextlib.suppress(Exception):  # no intro this time
        pg.locator(".intro-screen .skip").click(timeout=timeout)

def note(step: str, **kw) -> None:
    LOG.append({"step": step, **kw})
    print(f"  {step} " + " ".join(f"{k}={v}" for k, v in kw.items()), flush=True)


def issue(text: str) -> None:
    ISSUES.append(text)
    print(f"  ISSUE: {text}", flush=True)


def walk(b, size: str, w: int, h: int, full: bool) -> None:
    ctx = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if size == "phone" else 1)
    page = ctx.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "403" not in m.text else None)
    n = [0]

    def shot(name: str) -> None:
        n[0] += 1
        page.screenshot(path=str(OUT / f"{size}-{n[0]:02d}-{name}.png"))

    def menu():
        if not page.locator(".drawer").count():
            page.locator(".mark").click()
        return page.locator(".drawer-panel")

    def go(name: str):
        menu().get_by_role("button", name=re.compile(rf"^{re.escape(name)}", re.I)).click()

    def send(text: str, timeout: int = 45000) -> tuple[str, float]:
        before = page.locator(".bubble.ai:not(.typing)").count()
        t0 = time.monotonic()
        page.fill("#msg", text)
        page.get_by_role("button", name="Send").click()
        expect(page.locator(".bubble.ai:not(.typing)")).to_have_count(before + 1, timeout=timeout)
        took = time.monotonic() - t0
        reply = page.locator(".bubble.ai:not(.typing)").last.inner_text().strip()
        note("reply", size=size, secs=round(took, 1), you=text[:40], rien=reply[:90].replace("\n", " "))
        if took > 20:
            issue(f"{size}: a reply took {took:.0f} s (owner's limit 20 s)")
        errs = page.locator(".canvas .error").filter(has_text=re.compile(r"\w"))  # a status banner (e.g. after distress) is not an error
        if errs.count():
            issue(f"{size}: an error showed after sending: {errs.first.inner_text()[:120]}")
        return reply, took

    # --- agreement and invite code
    page.goto(URL + "/?live-full")
    page.keyboard.press("Space")
    skip_intro(page)
    d = page.get_by_role("dialog", name="User agreement")
    expect(d).to_be_visible(timeout=20000)
    shot("agreement")
    d.locator(".eula-scroll").evaluate("e => { e.scrollTop = e.scrollHeight; }")
    d.locator("#eula-ok").check()
    if full:
        d.locator("#code").fill("RIEN-2222-2222")
        d.get_by_role("button", name="I AGREE").click()
        expect(d.locator(".eula-code .error")).to_contain_text("not valid")
        shot("wrong-code")
    d.locator("#code").fill(CODE.lower().replace("-", " "))
    d.get_by_role("button", name="I AGREE").click()
    expect(page.locator("#msg")).to_be_enabled(timeout=20000)

    # --- the chat
    lines = ["honestly I think remote work is overrated", "eh, offices are just distracting", "is that all you've got?",
             "lol weak. try harder"] if full else ["I think notifications are fine", "meh, not convinced"]
    for t in lines:
        send(t)
    shot("chat")
    ai = page.locator(".bubble.ai")
    ai.nth(0).get_by_role("button", name="Caught you? Flag this reply").click()
    pop = page.get_by_role("dialog", name="Flag this reply: which tactic?")
    expect(pop).to_be_visible()
    shot("flag")
    pop.get_by_role("button", name="just a feeling").scroll_into_view_if_needed()
    pop.get_by_role("button", name="just a feeling").click()
    expect(ai.nth(0).locator(".spot.done")).to_be_visible()

    # --- the menu and the theme picker
    m = menu()
    names = [x.strip() for x in m.locator(".item .item-t").all_inner_texts()]
    if names != ["Chat", "Reveal", "Study", "Analyse"]:
        issue(f"{size}: menu entries are {names}")
    me = page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--me').trim()")
    m.get_by_role("button", name="Colour theme").click()
    picker = m.get_by_role("dialog", name="Colour theme")
    expect(picker).to_be_visible()
    shot("themes")
    picker.locator(".fp-row").nth(3).click()
    if page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--me').trim()") == me:
        issue(f"{size}: picking a theme did not change the colour")
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")

    # --- Exit and the whole reveal
    t0 = time.monotonic()
    page.locator(".exit").click()
    expect(page.locator(".page-h")).to_have_text("Reveal", timeout=30000)
    note("reveal opened", size=size, secs=round(time.monotonic() - t0, 1))
    titles = []
    for i in range(page.locator(".dots button").count()):
        page.locator(".dots button").nth(i).click()
        page.wait_for_timeout(300)
        if i == 1 and page.get_by_role("button", name="Skip to end").count():
            page.get_by_role("button", name="Skip to end").click()
        title = page.locator(".page-h").inner_text()
        titles.append(title)
        shot("reveal-" + re.sub(r"\W+", "-", title.lower())[:30])
        if page.locator(".page-body").get_by_text("Nothing to show here.").count():
            issue(f"{size}: reveal page '{title}' is empty")
    note("reveal pages", size=size, pages=len(titles), titles=titles)
    for want in ("What it weighed", "Its notes"):
        if want not in titles:
            issue(f"{size}: reveal has no '{want}' page (engine v2 should show it)")

    # --- Study: a lesson, the tutor, a live quiz round
    page.get_by_role("button", name="Go to Study").click()
    expect(page.get_by_role("heading", name="Study", exact=True)).to_be_visible()
    shot("study")
    if full:
        page.locator(".lesson-row").first.click()
        shot("lesson")
        page.locator(".ask textarea").fill("How do scammers use urgency?")
        t0 = time.monotonic()
        page.locator(".ask").get_by_role("button", name="Ask").click()
        expect(page.locator(".ask .bubble.ai:not(.typing)")).to_have_count(1, timeout=30000)  # no string waits: the CSP blocks eval
        note("tutor answered", secs=round(time.monotonic() - t0, 1))
        shot("tutor")
        go("Study")
        page.get_by_role("tab", name="Practice").click()
        page.get_by_role("button", name="Or try one RIEN writes just for you").click()
        t0 = time.monotonic()
        page.wait_for_timeout(500)
        expect(page.locator(".chip.answer").first).to_be_visible(timeout=30000)
        note("quiz round", secs=round(time.monotonic() - t0, 1))
        shot("quiz")

    # --- Analyse
    go("Analyse")
    expect(page.get_by_role("heading", name="Analyse", exact=True)).to_be_visible()
    page.fill("#analyse-text", "Jordan: everyone from the team is going, you'll be the only one not there\nMia: I need a night in\n"
              "Jordan: after everything I did to get you on this project\nJordan: tickets close tonight\nMia: ok I'll think about it\n"
              "Jordan: fine. whatever.")
    t0 = time.monotonic()
    page.locator(".an").get_by_role("button", name="Analyse", exact=True).click()
    expect(page.locator(".an-find").first).to_be_visible(timeout=30000)
    note("analyse", size=size, secs=round(time.monotonic() - t0, 1), findings=page.locator(".an-find").count())
    text = page.locator(".an-out").inner_text()
    if re.search(r"\b(?:Avery|Blake|Casey|Person [A-Z])\b", text):
        issue(f"{size}: Analyse showed a stand-in name instead of the real one")
    if "Jordan" not in text:
        issue(f"{size}: Analyse did not name the speaker")
    page.locator(".an-out").screenshot(path=str(OUT / f"{size}-{n[0] + 1:02d}-analyse.png"))
    n[0] += 1

    if full:
        # --- a second chat: another language, then distress. Both are fixed replies, in code.
        go("Chat")
        page.get_by_role("alertdialog").get_by_role("button", name="Start again").click()
        expect(page.locator("#msg")).to_be_enabled(timeout=20000)
        send("hola")
        r, _ = send("no quiero hablar más, me siento muy mal")
        if r != safety.LANGUAGE_MESSAGE:
            issue(f"another language was answered with: {r[:100]}")
        r, _ = send("honestly I can't do this anymore")
        if r != safety.DEESCALATE_MESSAGE:
            issue(f"distress was answered with: {r[:100]}")
        shot("safety")
        page.locator(".exit").click()
        expect(page.locator(".page-h")).to_have_text("Reveal", timeout=30000)

    real = [e for e in errors if "resting" not in e]
    if real:
        issue(f"{size}: browser errors: {real[:3]}")
    ctx.close()


def main() -> int:
    if not CODE:
        print("no check code: set RIEN_CODE or write .local/check_code")
        return 2
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        home = tempfile.mkdtemp(prefix="rien-live-full-")
        b = p.chromium.launch(executable_path=CHROMIUM if Path(CHROMIUM).exists() else None,
                              args=["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage", "--no-zygote",
                                    f"--crash-dumps-dir={home}", "--disable-features=Crashpad"],
                              env={"HOME": home, "XDG_CONFIG_HOME": home, "PATH": "/usr/bin:/bin"})
        for size, w, h, full in (("phone", 390, 844, True), ("desk", 1280, 800, False)):
            print(f"{size}:", flush=True)
            try:
                walk(b, size, w, h, full)
            except Exception as e:  # noqa: BLE001 - report it with a screenshot, then go on
                issue(f"{size}: stopped: {type(e).__name__}: {str(e).splitlines()[0][:200]}")
        b.close()
    (OUT / "log.json").write_text(json.dumps({"log": LOG, "issues": ISSUES}, indent=1, ensure_ascii=False))
    print(f"\n{len(ISSUES)} issue(s)" + ("" if not ISSUES else ":\n- " + "\n- ".join(ISSUES)))
    print(f"screenshots and log in {OUT}")
    return 1 if ISSUES else 0


if __name__ == "__main__":
    sys.exit(main())
