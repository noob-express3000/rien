"""Markdown emphasis in Rien's replies is removed where the reveal and the case file quote them as plain text."""

from __future__ import annotations

import pytest
from app.reveal_sections import _excerpt, plain


@pytest.mark.parametrize("raw,want", [
    ("what if you're *boringly* wrong", "what if you're boringly wrong"),
    ("they *can't* be fully opened", "they can't be fully opened"),
    ("**this** matters", "this matters"),
    ("check `response.confidence` first", "check response.confidence first"),
    ("_really_ though", "really though"),
    # not emphasis: left exactly as written (same rules as frontend/src/rich.ts)
    ("5 * 3 = 15", "5 * 3 = 15"),
    ("2*3*4", "2*3*4"),
    ("snake_case_name", "snake_case_name"),
    ("it*is*fine", "it*is*fine"),
    ("* spaced *", "* spaced *"),
    ("*unclosed emphasis", "*unclosed emphasis"),
])
def test_plain_removes_only_paired_emphasis(raw, want):
    assert plain(raw) == want


def test_the_excerpt_quotes_plain_text():
    assert _excerpt("so the design *is* the hook") == "so the design is the hook"
