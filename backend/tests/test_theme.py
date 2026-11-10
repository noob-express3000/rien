"""Req 6: the theme actually shipped (frontend/src/styles.css) meets WCAG AA and the flash limit."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from palettes import PAIRS, PALETTES, contrast  # noqa: E402

CSS = (ROOT / "frontend" / "src" / "styles.css").read_text()


def _tokens() -> dict[str, str]:
    block = re.search(r":root\s*{([^}]*)}", CSS).group(1)
    return {k.replace("-", "_"): v.lower() for k, v in re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})", block)}


def test_css_tokens_are_exactly_the_biohazard_palette():
    expected = {k: v.lower() for k, v in PALETTES["C · Biohazard"].items()}
    assert _tokens() == expected


@pytest.mark.parametrize("fg,bg,need,what", PAIRS)
def test_contrast_meets_wcag_aa(fg, bg, need, what):
    t = _tokens()
    assert contrast(t[fg], t[bg]) >= need, what


def test_motion_is_opt_in_and_no_fast_flashing():
    no_pref = CSS.split("@media (prefers-reduced-motion: no-preference)")
    assert len(no_pref) == 2
    before, inside = no_pref[0], no_pref[1].split("@keyframes")[0]
    assert "animation:" not in before.replace("/*", "\n/*")  # every animation lives inside the media query
    # glitch: one flash per 6 s cycle (≤ 3/s); breathe/blink are slow
    assert "glitch 6s" in inside and "breathe 5s" in inside and "blink 1.1s" in inside
    glitch = re.search(r"@keyframes glitch\s*{(.*?)}\s*@keyframes", CSS, re.S).group(1)
    assert glitch.count("%") <= 4


def test_exit_button_is_high_contrast_and_distinct():
    t = _tokens()
    assert contrast(t["exit_text"], t["exit_bg"]) >= 7
    exit_rule = re.search(r"\.exit\s*{([^}]*)}", CSS).group(1)
    assert "var(--exit-bg)" in exit_rule and "var(--exit-text)" in exit_rule and "2px solid" in exit_rule
