"""Does every game fit its window? Opens each arcade game at several window sizes (phones, laptops, a short wide browser), starts
it, takes one tap, and measures: the page must not scroll, and nothing in the play area may spill out of it or under the controls.
Writes screenshots to .local/fit/ and exits non-zero on any spill. Run: python scripts/game_fit.py [--only poker,mimic]"""

from __future__ import annotations

import argparse
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts")]

import uvicorn  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.providers import FakeProvider  # noqa: E402
from app.store import InMemoryStore  # noqa: E402
from e2e_ui import CHROMIUM, free_port  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = ROOT / ".local" / "fit"
# the owner's browser (1920 wide, ~920 tall under the tabs and taskbar), smaller laptops, phones upright and sideways
SIZES = [(1920, 920), (1366, 640), (1280, 560), (1024, 600), (390, 844), (360, 640), (844, 390)]
TOLERANCE = 2  # px

MEASURE = """() => {
  const r = (n) => n.getBoundingClientRect();
  const hit = (a, b) => a.left < b.right - 2 && a.right > b.left + 2 && a.top < b.bottom - 2 && a.bottom > b.top + 2;
  const body = document.querySelector('.canvas-body.game, .canvas-body');
  const head = document.querySelector('.g-head'), stage = document.querySelector('.g-stage'), foot = document.querySelector('.g-foot');
  const out = {scroll: body ? body.scrollHeight - body.clientHeight : 0, spills: []};
  if (!stage) return out;
  const s = r(stage), f = foot ? r(foot) : null, h = head ? r(head) : null;
  for (const n of stage.querySelectorAll('*')) {
    const b = r(n);
    if (!b.width || !b.height || getComputedStyle(n).visibility === 'hidden') continue;
    if (n.closest('.minimap')) continue;
    const name = n.className && n.className.baseVal === undefined ? (n.tagName.toLowerCase() + '.' + String(n.className).split(' ')[0]) : n.tagName.toLowerCase();
    if (b.top < s.top - 2 || b.bottom > s.bottom + 2) out.spills.push(`${name} spills the play area by ${Math.round(Math.max(s.top - b.top, b.bottom - s.bottom))}px`);
    if (b.left < s.left - 2 || b.right > s.right + 2) out.spills.push(`${name} spills sideways by ${Math.round(Math.max(s.left - b.left, b.right - s.right))}px`);
    if (h && hit(b, h)) out.spills.push(`${name} overlaps the title and score`);
    if (f && f.height && hit(b, f)) out.spills.push(`${name} overlaps the controls`);
  }
  if (foot) for (const n of foot.querySelectorAll('*')) {
    const b = r(n);
    if (b.height && (b.bottom > window.innerHeight + 2)) out.spills.push(`control ${n.tagName.toLowerCase()} is below the window`);
  }
  out.spills = [...new Set(out.spills)].slice(0, 6);
  return out;
}"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    only = {x.strip().lower() for x in args.only.split(",") if x.strip()}
    app = create_app(Settings(invite_pepper="m", require_invite=False, max_reply_delay_ms=100), InMemoryStore(), FakeProvider())
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    OUT.mkdir(parents=True, exist_ok=True)
    home = tempfile.mkdtemp()
    bad = 0
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROMIUM, args=["--no-sandbox", "--disable-gpu", "--no-zygote", f"--crash-dumps-dir={home}",
                              "--disable-features=Crashpad"], env={"HOME": home, "PATH": "/usr/bin:/bin"})
        for w, h in SIZES:
            page = b.new_context(viewport={"width": w, "height": h}).new_page()
            page.goto(f"http://127.0.0.1:{port}")
            page.keyboard.press("Space")
            page.get_by_role("dialog", name="User agreement").get_by_role("button", name="Arcade only").click()
            page.wait_for_timeout(300)

            def arcade(page=page):
                if not page.locator(".drawer").count():
                    page.locator(".mark").click()
                g = page.locator(".drawer details.group[data-group=ARCADE]")
                g.evaluate("e => { e.open = true; }")
                return g

            titles = [t.strip() for t in arcade().locator(".item.game .item-t").all_inner_texts()]
            page.keyboard.press("Escape")
            for title in titles:
                slug = title.lower().replace(" ", "-").replace("'", "")[:18]
                if only and not any(o in slug for o in only):
                    continue
                arcade().locator(".item.game", has_text=title).first.click()
                page.get_by_role("button", name="START").click()
                page.wait_for_timeout(600)
                m0 = page.evaluate(MEASURE)
                taps = page.locator(".g-foot button:enabled, .g-stage button:enabled")
                blocked = False
                if taps.count():
                    try:
                        taps.first.click(timeout=3000)
                    except Exception:  # noqa: BLE001 - something covers the control: report it, carry on
                        blocked = True
                page.wait_for_timeout(900)
                m1 = page.evaluate(MEASURE)
                page.screenshot(path=str(OUT / f"{w}x{h}-{slug}.png"))
                issues = ["the first control could not be tapped (covered)"] if blocked else []
                for when, m in (("start", m0), ("after a tap", m1)):
                    if m["scroll"] > TOLERANCE:
                        issues.append(f"{when}: page scrolls {m['scroll']}px")
                    issues += [f"{when}: {s}" for s in m["spills"]]
                if issues:
                    bad += 1
                    print(f"FAIL {w}x{h} {title}: " + "; ".join(issues[:5]))
                else:
                    print(f"ok   {w}x{h} {title}")
            page.context.close()
        b.close()
    server.should_exit = True
    print(f"\n{bad} game/size combinations do not fit" if bad else "\nevery game fits every size")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
