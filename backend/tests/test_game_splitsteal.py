"""Split or steal: the model's answer is kept only when it is exactly SPLIT or STEAL."""

from __future__ import annotations

import pytest
from app import games


@pytest.mark.parametrize("raw,want", [
    ({"move": "SPLIT"}, "SPLIT"), ({"move": " steal "}, "STEAL"), ({"move": "COOPERATE"}, None), ({"move": None}, None),
    ({"move": 1}, None), ({"move": ["STEAL"]}, None), ({}, None), ({"splitsteal": {"move": "STEAL"}}, "STEAL"),
])
def test_only_legal_moves_survive(raw, want):
    assert games.clean_move("splitsteal", raw, {})["move"] == want


def test_a_taunt_is_kept_short_and_without_digits():
    assert games.clean_move("splitsteal", {"move": "STEAL", "line": "Trust is cheap."}, {})["line"] == "Trust is cheap."
    assert games.clean_move("splitsteal", {"move": "STEAL", "line": "you scored 12 points, sucker friend of mine"}, {})["line"] == ""


def test_the_fake_builds_trust_then_steals():
    f = games.SPECS["splitsteal"].fake
    assert f({"history": ["SPLIT", "SPLIT"]})["move"] == "SPLIT"
    assert f({"history": ["SPLIT", "SPLIT", "SPLIT"]})["move"] == "STEAL"
    assert f({"history": ["STEAL"]})["move"] == "SPLIT"
    assert games.clean_move("splitsteal", f({"history": ["SPLIT"] * 3}), {})["move"] == "STEAL"


def test_the_reveal_text_is_specific_and_the_target_is_fifteen():
    s = games.SPECS["splitsteal"]
    assert s.rounds_to_win == 15 and "trust" in s.how_it_cheated and "first round" in s.how_it_cheated
