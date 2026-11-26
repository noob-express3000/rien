"""Req 6: the theme actually shipped (frontend/src/styles.css) meets WCAG AA and the flash limit, uses at most five interface
colours (owner, 2026-11-18), and keeps Exit distinct. Every theme in frontend/src/themes.ts is a full five-colour palette whose
Rien colour is computed (palettes.compute_rien), contrast-verified and distinct from the other four. The agreement and the intro
are exempt from theming: the stylesheet redeclares the default five and the tints on those two screens."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from palettes import (  # noqa: E402
    CURRENT,
    MIXES,
    PAIRS_E,
    PALETTES,
    RIEN_HUES,
    _hsl,
    compute_rien,
    contrast,
    delta_e76,
    hue_gap,
    load_themes,
    with_mixes,
)

CSS_RAW = (ROOT / "frontend" / "src" / "styles.css").read_text()
CSS = re.sub(r"/\*.*?\*/", "", CSS_RAW, flags=re.S)  # comments stripped, so selectors are clean
HEX = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")


SCREENS = (".eula-screen", ".intro-screen")


def _first_block() -> tuple[str, str]:
    """(selector list, body) of the rule that declares the five colour tokens."""
    m = re.search(r"([^{}]*)\{([^}]*--bg:\s*#[^}]*)\}", CSS)
    return m.group(1).strip(), m.group(2)


def _tint_block() -> tuple[str, str]:
    m = re.search(r"([^{}]*)\{([^}]*--surface:[^}]*)\}", CSS)
    return m.group(1).strip(), m.group(2)


def _tokens() -> dict[str, str]:
    block = _first_block()[1]
    return {k.replace("-", "_"): v.lower() for k, v in re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})", block)}


TS = (ROOT / "frontend" / "src" / "themes.ts").read_text()
THEMES = load_themes()
KEYS = ("bg", "text", "dim", "me", "rien")


def _palette(th: dict[str, str]) -> dict[str, str]:
    return {k: th[k] for k in KEYS}


def test_css_tokens_are_exactly_the_current_palette_and_there_are_five():
    expected = {k: v.lower() for k, v in PALETTES[CURRENT].items()}
    assert _tokens() == expected
    assert len(expected) == 5


def test_no_sixth_colour_hides_anywhere_in_the_stylesheet():
    """Every hex colour in the file is one of the five. A theme's colour lives in themes.ts and replaces yours; it adds none.
    Shade (black, rgba) is not a colour."""
    allowed = set(PALETTES[CURRENT].values()) | {"#000", "#000000"}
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


def test_the_parser_skips_no_theme():
    declared = re.findall(r'\bid:\s*"', TS)
    assert len(THEMES) == len(declared), "a line in themes.ts does not match the one-line format and was skipped"


def test_themes_are_data_with_unique_ids_and_the_default_is_the_stylesheet_palette():
    ids = [t["id"] for t in THEMES]
    assert len(THEMES) >= 12 and len(set(ids)) == len(ids)
    assert len({(t["bg"], t["me"]) for t in THEMES}) == len(THEMES)
    assert ids[0] == "fog" and _palette(THEMES[0]) == _tokens()  # the first is exactly what styles.css ships, rien included
    assert "html.theme-" not in CSS  # no per-theme CSS rule: the picker sets the five variables


@pytest.mark.parametrize("th", THEMES, ids=lambda t: t["id"])
@pytest.mark.parametrize("fg,bg,need,what", PAIRS_E)
def test_every_theme_meets_wcag_aa_with_its_own_five_colours(th, fg, bg, need, what):
    t = with_mixes(_palette(th))
    assert contrast(t[fg], t[bg]) >= need, f"{th['id']}: {what}"


@pytest.mark.parametrize("th", THEMES, ids=lambda t: t["id"])
def test_rien_is_computed_not_picked(th):
    assert th["rien"] == compute_rien(th["bg"], th["text"], th["dim"], th["me"])


@pytest.mark.parametrize("th", THEMES, ids=lambda t: t["id"])
def test_rien_is_distinct_from_me_text_and_dim(th):
    assert delta_e76(th["rien"], th["me"]) >= 35
    assert delta_e76(th["rien"], th["text"]) >= 30
    assert delta_e76(th["rien"], th["dim"]) >= 30


@pytest.mark.parametrize("th", THEMES, ids=lambda t: t["id"])
def test_rien_is_the_most_saturated_colour(th):
    rien = _hsl(th["rien"])[1]
    assert all(rien >= _hsl(th[k])[1] for k in KEYS if k != "rien"), th["id"]


def test_at_least_one_theme_leaves_the_red_family():
    assert any(hue_gap(_hsl(t["rien"])[0], 0) > 30 for t in THEMES)
    assert any(hue_gap(_hsl(t["rien"])[0], 0) <= 30 for t in THEMES)  # and red is still used where it works


def test_compute_rien_avoids_a_red_room_and_a_red_me():
    for bg, me in (("#170a0b", "#d9b8a0"), ("#0c0c0d", "#e88a8a"), ("#1a0506", "#ff9a9a")):
        out = compute_rien(bg, "#f0e2dd", "#b4978f", me)
        assert hue_gap(_hsl(out)[0], 0) > 30, (bg, me, out)


def test_compute_rien_fails_loudly_when_nothing_works():
    with pytest.raises(ValueError):
        compute_rien("#808080", "#8a8a8a", "#858585", "#838383")


@pytest.mark.parametrize("hue", range(0, 360, 30))
def test_compute_rien_over_a_grid_of_me_hues_satisfies_every_constraint_or_raises(hue):
    import colorsys

    r, g, b = colorsys.hls_to_rgb(hue / 360, 0.78, 0.55)
    me = "#" + "".join(f"{round(c * 255):02x}" for c in (r, g, b))
    bg, text, dim = "#0c0c0d", "#ebe7e0", "#9a9893"
    try:
        rien = compute_rien(bg, text, dim, me)
    except ValueError:
        pytest.skip("no Rien fits this me hue")  # a skip, not a pass; the test below counts how many hues succeed
    t = with_mixes({"bg": bg, "text": text, "dim": dim, "me": me, "rien": rien})
    for fg, back, need, what in PAIRS_E:
        if "rien" in (fg, back) or "rien_bg" in (fg, back):  # the pairs between the other colours are the palette's, not Rien's
            assert contrast(t[fg], t[back]) >= need, what
    assert contrast(t["dim"], t["rien_bg"]) >= 4.5
    assert delta_e76(rien, me) >= 35 and delta_e76(rien, text) >= 30 and delta_e76(rien, dim) >= 30
    assert hue_gap(_hsl(rien)[0], hue) >= 49  # 50 degrees, less hex rounding
    assert any(hue_gap(_hsl(rien)[0], h) < 1 for h in RIEN_HUES)


def test_compute_rien_succeeds_for_most_me_hues():
    import colorsys

    ok = 0
    for hue in range(0, 360, 30):
        r, g, b = colorsys.hls_to_rgb(hue / 360, 0.78, 0.55)
        me = "#" + "".join(f"{round(c * 255):02x}" for c in (r, g, b))
        try:
            compute_rien("#0c0c0d", "#ebe7e0", "#9a9893", me)
            ok += 1
        except ValueError:
            pass
    assert ok >= 10, ok  # of 12; a function that always raised would pass the grid test above vacuously


def test_the_picker_sets_exactly_the_five_tokens_and_a_swatch_background():
    """If the picker ever set another property, a sixth colour or a layout change could ride in on a theme."""
    frame = (ROOT / "frontend" / "src" / "frame.ts").read_text()
    table = re.search(r"THEME_TOKENS = \[(.*?)\] as const", frame, re.S).group(1)
    tokens = set(re.findall(r'"(--[\w-]+)"', table))
    literal = set(re.findall(r'setProperty\("([\w-]+)"', frame))
    assert tokens | literal == {"--bg", "--text", "--dim", "--me", "--rien", "background"}
    assert tokens == {"--bg", "--text", "--dim", "--me", "--rien"}
    assert "setProperty(token, t[key])" in frame and "removeProperty(token)" in frame  # the default removes all five


def test_no_html_theme_class_rules_in_the_stylesheet():
    assert "html.theme-" not in CSS


def test_the_exempt_screens_redeclare_the_five_default_colours():
    selector, body = _first_block()
    assert selector.startswith(":root")
    for screen in SCREENS:
        assert screen in [x.strip() for x in selector.split(",")], f"{screen} would inherit the theme from <html>"
    assert _tokens() == {k: v.lower() for k, v in PALETTES[CURRENT].items()}
    assert len(re.findall(r"--[\w-]+:", body)) == 5


def test_the_exempt_screens_recompute_the_tints_from_their_own_colours():
    selector, body = _tint_block()
    parts = [x.strip() for x in selector.split(",")]
    assert ":root" in parts
    for screen in SCREENS:
        assert screen in parts, f"{screen} would use tints computed from the themed colours"
    assert set(re.findall(r"--([\w-]+):", body)) == {"surface", "surface-2", "line", "me-bg", "rien-bg", "rien-line"}


@pytest.mark.parametrize("name", ["eula.ts", "boot.ts"])
def test_the_exempt_screens_never_touch_theme_tokens(name):
    src = (ROOT / "frontend" / "src" / name).read_text()
    assert "setProperty" not in src and "removeProperty" not in src
    assert not re.search(r"--(bg|text|dim|me|rien)\b", src)
    assert "THEMES" not in src and "applyTheme" not in src


@pytest.mark.parametrize("screen", SCREENS)
def test_the_exempt_screens_set_their_own_text_colour(screen):
    """Without it the screen inherits the themed body text (found by the e2e check: the agreement's paragraphs were themed)."""
    rule = re.search(r"(?m)^" + re.escape(screen) + r"\s*\{([^}]*)\}", CSS).group(1)
    assert re.search(r"(?<![-\w])color:\s*var\(--text\)", rule)


def test_every_colour_the_exempt_screens_use_goes_through_a_variable():
    """The scoped redeclaration only covers colours that are var(--...). A raw hex or named colour would be unthemed but also
    unreviewed; allow only var(), black shade, transparent and currentColor. Every rule is parsed (comments stripped, comma
    groups and nested at-rules included) and any rule whose selector mentions an exempt screen is checked, in any property."""
    css = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    checked = 0
    for rule in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        selector, body = rule.group(1).strip(), rule.group(2)
        if not re.search(r"\.eula-|\.intro-screen", selector) or selector.startswith(":root,"):  # the redeclaration itself
            continue
        checked += 1
        for decl in body.split(";"):
            prop, _, val = decl.partition(":")
            if prop.strip().startswith("--"):
                continue
            assert not (HEX.search(val) and val.strip() not in ("#000", "#000000")), (selector, decl)
            assert not re.search(r"(?<![\w-])(red|blue|green|white|gray|grey|yellow|orange|purple|pink)\b", val), (selector, decl)
    assert checked >= 20, checked  # the parser really saw the exempt screens' rules


def test_popups_over_the_exempt_screens_get_the_default_look():
    """Toasts and overlays are appended to <body>, outside the two screens; while a screen is up they redeclare the defaults too."""
    css = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    sel = "body:has(.eula-screen, .intro-screen) > :is(.toast, .overlay)"
    assert css.count(sel + " {") == 3  # five colours, tints, and the text colour
    for name in ("--bg", "--text", "--dim", "--me", "--rien", "--surface", "--rien-line"):
        rules = [m.group(2) for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css) if m.group(1).strip() == sel and name + ":" in m.group(2)]
        assert len(rules) == 1, name


def test_no_selector_list_with_root_contains_has():
    """An engine without :has() drops a whole rule whose selector list contains it; :root must never share such a list."""
    for m in re.finditer(r"([^{}]+)\{", CSS):
        selector = m.group(1).strip()
        if ":root" in selector:
            assert ":has(" not in selector, selector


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
