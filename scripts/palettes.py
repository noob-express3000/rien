"""Candidate palettes + WCAG contrast check + preview render + the theme maths.

    python scripts/palettes.py            # contrast table (fails if any required pair < threshold)
    python scripts/palettes.py --render   # also writes docs/palette-preview.{html,png}
    python scripts/palettes.py --themes   # per-theme contrast table for frontend/src/themes.ts, and Rien drift check
    python scripts/palettes.py --emit ID NAME BG TEXT DIM ME   # the ready-to-paste themes.ts line, with Rien computed

Each theme is a full five-colour palette (bg, text, dim, me, rien). Owner, this session: "We cannot guarantee red will
always stand out". So Rien's colour is not fixed: compute_rien() picks it per theme, red when red works, another hue when
it does not, and verifies contrast and perceptual distance. Never hand-pick a theme's rien; use --emit.
"""

from __future__ import annotations

import colorsys
import html
import os
import re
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
# The owner's rule: at most five interface colours (2026-11-18: "you are neutral, friendly and unassuming; Rien is always dark
# and aggressive"). Each theme is a full palette and Rien is computed per theme (compute_rien). Everything else is a tint (MIXES).
PALETTES["E · Five"] = {"bg": "#0c0c0d", "text": "#ebe7e0", "dim": "#9a9893", "me": "#a9bccb", "rien": "#ef4c52"}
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
    ("rien", "surface_2", 4.5, "Rien's colour on raised surfaces"),
]
THEME_PAIRS = PAIRS_E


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


def _hsl(hex_: str) -> tuple[float, float, float]:
    """(hue in degrees, saturation, lightness) of a hex colour."""
    h = hex_.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hue, light, sat = colorsys.rgb_to_hls(r, g, b)
    return hue * 360, sat, light


def _hex(hue: float, sat: float, light: float) -> str:
    r, g, b = colorsys.hls_to_rgb((hue % 360) / 360, light, sat)
    return "#" + "".join(f"{round(c * 255):02x}" for c in (r, g, b))


def hue_gap(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


def _lab(hex_: str) -> tuple[float, float, float]:
    h = hex_.lstrip("#")
    r, g, b = (_lin(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4))
    x, y, z = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047, 0.2126729 * r + 0.7151522 * g + 0.0721750 * b, \
        (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883

    def f(t: float) -> float:
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116

    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e76(a: str, b: str) -> float:
    return sum((p - q) ** 2 for p, q in zip(_lab(a), _lab(b), strict=True)) ** 0.5


# Candidate Rien hues, most alarming first: the shipped red (the hue of #ef4a50), then its neighbours in the red family
# (red-orange, crimson), then orange, magenta, yellow-orange, violet, gold, green and cyan for rooms where red cannot work.
RIEN_HUES = (357.82, 14, 335, 30, 305, 50, 280, 160, 190)
RIEN_SAT, RIEN_L0, RIEN_STEP = 0.8376, 0.6137, 0.005  # saturation and lightness of #ef4a50: Rien stays the most vivid colour
MIN_DE_ME, MIN_DE_TEXT = 35, 30


def _rien_ok(p: dict[str, str]) -> bool:
    t = with_mixes(p)
    return all(contrast(t[a], t[b]) >= 4.5 for a, b in (
        ("rien", "bg"), ("rien", "surface_2"), ("rien", "rien_bg"), ("text", "rien_bg"), ("dim", "rien_bg")))


def compute_rien(bg: str, text: str, dim: str, me: str) -> str:
    """Rien's colour for a theme. Raises ValueError when no candidate passes (a bad palette fails loudly).

    For each candidate hue (RIEN_HUES order) that keeps clear of me's hue (50 degrees, when me is coloured) and of a tinted
    bg's hue (40 degrees), find the lightness nearest RIEN_L0 (darker first on ties: Rien is dark and aggressive) at which
    every Rien contrast pair passes, then require CIELAB distance >= 35 from me and >= 30 from text and dim."""
    # The saturation cutoffs (0.15 me, 0.25 room) are a cliff: a room at 0.24 (Rose) skips the room-hue rule. That is safe, not a
    # gap: below the cutoff the room is near-neutral, and a candidate near its hue is still held by the contrast pairs and the
    # CIELAB distance gates below (test_theme.py checks every shipped theme against all of them).
    me_h, me_s, _ = _hsl(me)
    bg_h, bg_s, _ = _hsl(bg)
    steps = int(1 / RIEN_STEP)
    for hue in RIEN_HUES:
        if me_s >= 0.15 and hue_gap(hue, me_h) < 50:
            continue
        if bg_s >= 0.25 and hue_gap(hue, bg_h) < 40:
            continue
        for k in range(steps + 1):
            for light in sorted({RIEN_L0 - k * RIEN_STEP, RIEN_L0 + k * RIEN_STEP}):
                if not 0.2 <= light <= 0.9:
                    continue
                cand = _hex(hue, RIEN_SAT, light)
                if (_rien_ok({"bg": bg, "text": text, "dim": dim, "me": me, "rien": cand})
                        and delta_e76(cand, me) >= MIN_DE_ME and delta_e76(cand, text) >= MIN_DE_TEXT
                        and delta_e76(cand, dim) >= MIN_DE_TEXT):
                    return cand
    raise ValueError(f"no Rien colour works on bg {bg} text {text} dim {dim} me {me}")


THEMES_TS = ROOT / "frontend" / "src" / "themes.ts"
_THEME_LINE = re.compile(r'{\s*id:\s*"([\w-]+)",\s*name:\s*"([^"]+)"' + "".join(
    rf',\s*{k}:\s*"(#[0-9a-fA-F]{{6}})"' for k in ("bg", "text", "dim", "me", "rien")) + r"\s*}")


def load_themes() -> list[dict[str, str]]:
    """The themes in frontend/src/themes.ts, in order, as dicts with id, name, bg, text, dim, me, rien (hex lowercased)."""
    keys = ("id", "name", "bg", "text", "dim", "me", "rien")
    return [{k: (v.lower() if v.startswith("#") else v) for k, v in zip(keys, m, strict=True)}
            for m in _THEME_LINE.findall(THEMES_TS.read_text())]


def emit(tid: str, name: str, bg: str, text: str, dim: str, me: str) -> str:
    rien = compute_rien(bg, text, dim, me)
    return f'  {{ id: "{tid}", name: "{name}", bg: "{bg}", text: "{text}", dim: "{dim}", me: "{me}", rien: "{rien}" }},'


def check_themes() -> bool:
    ok = True
    themes = load_themes()
    declared = len(re.findall(r'\bid:\s*"', THEMES_TS.read_text()))
    if len(themes) != declared:
        print(f"FAIL parsed {len(themes)} themes but themes.ts declares {declared}")
        ok = False
    for th in themes:
        t = with_mixes({k: th[k] for k in ("bg", "text", "dim", "me", "rien")})
        fails = [(what, contrast(t[a], t[b])) for a, b, need, what in THEME_PAIRS if contrast(t[a], t[b]) < need]
        try:
            drift = compute_rien(th["bg"], th["text"], th["dim"], th["me"]) != th["rien"]
        except ValueError:
            drift = True
        low = min(contrast(t[a], t[b]) for a, b, _, _ in THEME_PAIRS)
        hue = _hsl(th["rien"])[0]
        print(f"{'FAIL' if fails or drift else 'ok  '} {th['id']:9} rien {th['rien']} hue {hue:5.1f}  min contrast {low:5.2f}"
              + ("  DRIFT: rien is not compute_rien()" if drift else ""))
        for what, r in fails:
            print(f"       FAIL {r:5.2f}  {what}")
        ok &= not fails and not drift
    return ok and len(themes) >= 12


def check() -> bool:
    ok = True
    for name, p in PALETTES.items():
        if name == CURRENT:  # the five-colour palette is checked below, with its tints
            continue
        print(f"\n{name}")
        for fg, bg, need, what in PAIRS:
            r = contrast(p[fg], p[bg])
            flag = "ok " if r >= need else "FAIL"
            ok &= r >= need
            print(f"  {flag} {r:5.2f} (need {need})  {what}")
    print(f"\n{CURRENT}")
    t = with_mixes(PALETTES[CURRENT])
    for fg, bg, need, what in PAIRS_E:
        r = contrast(t[fg], t[bg])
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
    if "--emit" in sys.argv:
        print(emit(*sys.argv[sys.argv.index("--emit") + 1:][:6]))
        sys.exit(0)
    if "--themes" in sys.argv:
        sys.exit(0 if check_themes() else 1)
    passed = check()
    if "--render" in sys.argv:
        render()
    sys.exit(0 if passed else 1)
