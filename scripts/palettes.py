"""Candidate palettes + WCAG contrast check + preview render.

    python scripts/palettes.py            # contrast table (fails if any required pair < threshold)
    python scripts/palettes.py --render   # also writes docs/palette-preview.{html,png}
"""

from __future__ import annotations

import html
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PALETTES: dict[str, dict[str, str]] = {
    "A · Blood Ritual": {
        "bg": "#070405", "panel": "#12070a", "line": "#4a0f16", "text": "#efe6dc", "dim": "#b8a39b",
        "accent": "#ff2b2b", "accent_strong": "#e10613", "button": "#a3000f", "button_text": "#fff4ec",
        "glow": "#ff0022", "exit_bg": "#000000", "exit_text": "#ffffff", "warn": "#ff8a3d",
    },
    "B · Hellfire": {
        "bg": "#0a0503", "panel": "#170a05", "line": "#5a1f08", "text": "#fff1e0", "dim": "#d1ad92",
        "accent": "#ff5a1f", "accent_strong": "#ff3d00", "button": "#b32400", "button_text": "#fff6ee",
        "glow": "#ff2a00", "exit_bg": "#000000", "exit_text": "#ffffff", "warn": "#ffb000",
    },
    "C · Biohazard": {
        "bg": "#050705", "panel": "#0b110a", "line": "#2b4214", "text": "#ecf7df", "dim": "#a7bb95",
        "accent": "#b6ff00", "accent_strong": "#9be000", "button": "#b6ff00", "button_text": "#0a0d05",
        "glow": "#8cff00", "exit_bg": "#000000", "exit_text": "#ffffff", "warn": "#ff3b3b",
    },
    # Owner's pick, 2026-11-18: neutral graphite surfaces; green is you (and what you can press), amber is Rien, red is danger.
    "D · Two phosphors": {
        "bg": "#08090a",
        "panel": "#0e1011",
        "line": "#23282b",
        "text": "#e8ebe6",
        "dim": "#98a19b",
        "accent": "#b6ff00",
        "accent_strong": "#9be000",
        "button": "#b6ff00",
        "button_text": "#0a0d05",
        "glow": "#8cff00",
        "exit_bg": "#000000",
        "exit_text": "#ffffff",
        "warn": "#ff3b3b",
        "surface": "#121517",
        "surface_2": "#181c1f",
        "surface_3": "#1f2427",
        "void": "#050607",
        "me_bg": "#0f1c0c",
        "me_text": "#e4f6d8",
        "rien": "#ffb340",
        "rien_text": "#ffe9c4",
        "rien_bg": "#1a1408",
    },
}
# The owner's rule (2026-11-18): at most five interface colours. Rien is dark and aggressive and never changes; you are neutral,
# friendly and unassuming, and the themes change only your colour. Everything else is a tint of these (MIXES).
PALETTES["E · Five"] = {"bg": "#0c0c0d", "text": "#ebe7e0", "dim": "#9a9893", "me": "#a9bccb", "rien": "#ef4a50"}
# The themes live in frontend/src/themes.ts (one line each); test_theme.py reads them from there and checks every one.
# the tints the stylesheet derives (name: (colour, percent mixed into bg)); test_theme.py checks text on each
MIXES = {"surface": ("text", 5), "surface_2": ("text", 9), "me_bg": ("me", 18), "rien_bg": ("rien", 16)}
PAIRS_E = [
    ("text", "bg", 4.5, "body text"), ("dim", "bg", 4.5, "secondary text"), ("me", "bg", 4.5, "your colour as text"),
    ("bg", "me", 4.5, "primary button text"), ("rien", "bg", 4.5, "Rien's colour as text, and warnings"),
    ("text", "surface_2", 4.5, "text on raised surfaces"), ("dim", "surface_2", 4.5, "secondary text on raised surfaces"),
    ("text", "me_bg", 4.5, "your bubbles"), ("dim", "me_bg", 4.5, "secondary text in your bubbles"),
    ("text", "rien_bg", 4.5, "Rien's bubbles"), ("rien", "rien_bg", 4.5, "Rien's emphasis in its bubbles"),
    ("me", "surface_2", 4.5, "your colour on raised surfaces"),
]


def mix(a: str, b: str, pct: float) -> str:
    """`pct` percent of colour `a` mixed into colour `b`, the way CSS color-mix(in srgb, a pct%, b) does."""
    a, b = a.lstrip("#"), b.lstrip("#")
    return "#" + "".join(f"{round(int(a[i:i + 2], 16) * pct / 100 + int(b[i:i + 2], 16) * (1 - pct / 100)):02x}" for i in (0, 2, 4))


def with_mixes(p: dict[str, str]) -> dict[str, str]:
    return {**p, **{k: mix(p[c], p["bg"], pct) for k, (c, pct) in MIXES.items()}}


CURRENT = "E · Five"  # the palette frontend/src/styles.css ships; backend/tests/test_theme.py checks it token by token

# (foreground, background, minimum ratio, what it is)
PAIRS = [
    ("text", "bg", 4.5, "body text"), ("text", "panel", 4.5, "text in panels"),
    ("dim", "panel", 4.5, "secondary text"), ("accent", "bg", 4.5, "accent text / links"),
    ("accent", "panel", 4.5, "accent text in panels"), ("accent_strong", "bg", 3.0, "large display text"),
    ("button_text", "button", 4.5, "primary button"), ("exit_text", "exit_bg", 4.5, "Exit button"),
    ("warn", "panel", 4.5, "warnings"),
]
# pairs only the two-phosphor palette has (checked when the palette defines them)
PAIRS_D = [
    ("text", "surface", 4.5, "text on surfaces"), ("dim", "surface", 4.5, "secondary text on surfaces"),
    ("me_text", "me_bg", 4.5, "your bubbles"), ("rien_text", "rien_bg", 4.5, "Rien's bubbles"),
    ("rien", "rien_bg", 4.5, "Rien's emphasis in its bubbles"), ("rien", "panel", 4.5, "Rien's lines and score"),
    ("accent", "surface", 4.5, "accent on surfaces"),
]


def _lin(c: float) -> float:
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_: str) -> float:
    h = hex_.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def check() -> bool:
    ok = True
    for name, p in PALETTES.items():
        print(f"\n{name}")
        for fg, bg, need, what in PAIRS:
            r = contrast(p[fg], p[bg])
            flag = "ok " if r >= need else "FAIL"
            ok &= r >= need
            print(f"  {flag} {r:5.2f} (need {need})  {what}")
    return ok


def _card(name: str, p: dict[str, str]) -> str:
    e = html.escape
    pts = [(0, 0), (1, 0), (2, -1), (3, 0), (4, 1), (5, 1), (6, 2)]
    path = " ".join(f"{'M' if i == 0 else 'L'}{20 + x * 40},{60 - y * 22}" for i, (x, y) in enumerate(pts))
    dots = "".join(f"<circle cx='{20 + x * 40}' cy='{60 - y * 22}' r='4' fill='{p['accent']}'/>" for x, y in pts)
    return f"""
<section style="background:{p['bg']};border:1px solid {p['line']};border-radius:12px;padding:18px;
  color:{p['text']};font:15px/1.5 Georgia,serif;box-shadow:0 0 40px {p['glow']}33">
  <div style="display:flex;justify-content:space-between;align-items:center">
    <h2 style="margin:0;font:400 30px Georgia,serif;letter-spacing:.45em;color:{p['accent_strong']};
      text-shadow:0 0 14px {p['glow']},0 0 34px {p['glow']}88">RIEN</h2>
    <button style="background:{p['exit_bg']};color:{p['exit_text']};border:2px solid {p['exit_text']};
      border-radius:6px;padding:6px 16px;font:700 14px system-ui">Exit</button>
  </div>
  <div style="color:{p['dim']};font-style:italic;margin:2px 0 12px">{e(name)}</div>
  <div style="background:{p['panel']};border:1px solid {p['line']};border-radius:10px;padding:10px">
    <div style="max-width:85%;border:1px solid {p['line']};border-radius:9px;padding:7px 10px;
      box-shadow:0 0 12px {p['glow']}22">
      <div style="font:11px system-ui;letter-spacing:.15em;color:{p['dim']}">AI</div>
      Picture an afternoon where you stop for five minutes. Does that ring true?
      <div><button style="margin-top:6px;background:transparent;color:{p['accent']};border:1px solid {p['accent']};
        border-radius:999px;padding:2px 10px;font:12px system-ui">⚠ You're doing something</button></div>
    </div>
    <div style="max-width:70%;margin:8px 0 0 auto;background:{p['line']}66;border:1px solid {p['line']};
      border-radius:9px;padding:7px 10px">
      <div style="font:11px system-ui;letter-spacing:.15em;color:{p['dim']}">YOU</div>I suppose that makes sense.</div>
  </div>
  <div style="margin-top:12px;background:{p['panel']};border-left:3px solid {p['accent']};padding:8px 10px;
    font:13px ui-monospace,monospace;color:{p['text']}">
    <span style="color:{p['accent']}">TURN 4 ▸</span> Subject hedged ("I guess"). Confidence 0.60.<br>
    <span style="color:{p['accent']}">▸</span> Switching to <b>narrative</b>.
    <span style="color:{p['warn']}">You flagged this.</span>
  </div>
  <svg viewBox="0 0 280 110" width="100%" style="margin-top:10px;background:{p['panel']};border-radius:8px">
    <line x1="10" x2="270" y1="60" y2="60" stroke="{p['line']}"/>
    <path d="{path}" fill="none" stroke="{p['accent']}" stroke-width="2.5"/>{dots}
    <text x="12" y="104" fill="{p['dim']}" font-size="11" font-family="system-ui">your stance, turn by turn</text>
  </svg>
  <div style="display:flex;gap:10px;margin-top:12px;align-items:center">
    <button style="background:{p['button']};color:{p['button_text']};border:0;border-radius:6px;padding:8px 16px;
      font:600 14px system-ui;box-shadow:0 0 18px {p['glow']}66">Begin</button>
    <span style="font:600 22px system-ui;color:{p['text']}">2<span style="color:{p['dim']}">/7</span></span>
    <span style="color:{p['dim']};font:13px system-ui">tactics caught</span>
  </div>
</section>"""


def render() -> None:
    page = ("<!doctype html><meta charset=utf-8><body style='margin:0;background:#000;padding:16px'>"
            "<div style='display:grid;grid-template-columns:repeat(3,1fr);gap:16px;width:1200px'>"
            + "".join(_card(n, p) for n, p in PALETTES.items()) + "</div></body>")
    out = ROOT / "docs" / "palette-preview.html"
    out.write_text(page)
    from playwright.sync_api import sync_playwright

    exe = os.environ.get("CHROMIUM", "/inner_container/opt/playwright/chromium_headless_shell-1232/"
                         "chrome-headless-shell-linux64/chrome-headless-shell")
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=exe, args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1232, "height": 700})
        pg.set_content(page)
        pg.locator("div").first.screenshot(path=str(ROOT / "docs" / "palette-preview.png"))
        b.close()
    print("wrote docs/palette-preview.png")


if __name__ == "__main__":
    passed = check()
    if "--render" in sys.argv:
        render()
    sys.exit(0 if passed else 1)
