"""Req 6: the theme actually shipped (frontend/src/styles.css) meets WCAG AA and the flash limit, uses at most five interface
colours (owner, 2026-11-18), keeps Rien's colour the same in every theme, and keeps Exit distinct."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from palettes import CURRENT, MIXES, PAIRS_E, PALETTES, THEMES_E, contrast, with_mixes  # noqa: E402

CSS = (ROOT / "frontend" / "src" / "styles.css").read_text()
HEX = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")


def _tokens() -> dict[str, str]:
    block = re.search(r":root\s*{([^}]*)}", CSS).group(1)
    return {k.replace("-", "_"): v.lower() for k, v in re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})", block)}


THEMES = re.findall(r"html\.theme-([\w-]+)\s*{([^}]*)}", CSS)


def _theme(block: str) -> dict[str, str]:
    return {**_tokens(), **{k.replace("-", "_"): v.lower() for k, v in re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})", block)}}


def test_css_tokens_are_exactly_the_current_palette_and_there_are_five():
    expected = {k: v.lower() for k, v in PALETTES[CURRENT].items()}
    assert _tokens() == expected
    assert len(expected) == 5


def test_no_sixth_colour_hides_anywhere_in_the_stylesheet():
    """Every hex colour in the file is one of the five, or a theme's version of yours. Shade (black, rgba) is not a colour."""
    allowed = set(PALETTES[CURRENT].values()) | {v for t in THEMES_E.values() for v in t.values()} | {"#000", "#000000"}
    found = {h.lower() for h in HEX.findall(CSS)}
    assert found <= {a.lower() for a in allowed}, sorted(found - allowed)
    rgba = set(re.findall(r"rgba\((\d+),\s*(\d+),\s*(\d+)", CSS))
    assert rgba <= {("0", "0", "0"), ("255", "255", "255")}, rgba  # black shade and the glass's faint highlight only


def test_tints_in_the_stylesheet_match_the_ones_the_contrast_test_checks():
    for name, (colour, pct) in MIXES.items():
        rule = re.search(rf"--{name.replace('_', '-')}:\s*color-mix\(in srgb, var\(--{colour}\) {pct}%, var\(--bg\)\)", CSS)
        assert rule, f"--{name} is not color-mix({colour} {pct}%, bg)"


@pytest.mark.parametrize("fg,bg,need,what", PAIRS_E)
def test_contrast_meets_wcag_aa(fg, bg, need, what):
    t = with_mixes(_tokens())
    assert contrast(t[fg], t[bg]) >= need, what


def test_the_themes_exist_and_change_only_your_colour():
    assert {name for name, _ in THEMES} == set(THEMES_E)
    for name, block in THEMES:
        changed = set(re.findall(r"--([\w-]+):", block))
        assert changed == {"me"}, f"{name} changes {changed}: themes may change only your colour, never Rien's"


@pytest.mark.parametrize("name,block", THEMES)
@pytest.mark.parametrize("fg,bg,need,what", PAIRS_E)
def test_every_theme_meets_wcag_aa_too(name, block, fg, bg, need, what):
    t = with_mixes(_theme(block))
    assert contrast(t[fg], t[bg]) >= need, f"{name}: {what}"


def test_motion_is_opt_in_and_no_fast_flashing():
    no_pref = CSS.split("@media (prefers-reduced-motion: no-preference)")
    assert len(no_pref) == 2
    before, inside = no_pref[0], no_pref[1].split("@keyframes")[0]
    assert "animation:" not in before.replace("/*", "\n/*")  # every animation lives inside the media query
    # the glow breathes slowly, the caret blinks at ~1 Hz, the stamp and the reveal play once: nothing above 3 flashes/s
    assert "breathe 5s" in inside and "blink 1.1s" in inside and "stamp .22s ease-out 1" in inside
    assert "corrupt .9s ease-out 1" in inside
    assert "infinite" not in inside.replace("breathe 5s ease-in-out infinite", "").replace("blink 1.1s steps(1, end) infinite", "")


def test_exit_button_is_high_contrast_and_distinct():
    t = _tokens()
    assert contrast(t["text"], t["bg"]) >= 7
    exit_rule = re.search(r"\.exit\s*{([^}]*)}", CSS).group(1)
    assert "var(--bg)" in exit_rule and "var(--text)" in exit_rule and "2px solid" in exit_rule
