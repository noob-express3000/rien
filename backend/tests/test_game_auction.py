"""Dollar auction: the model's answer is kept only when it is exactly RAISE or FOLD."""

from __future__ import annotations

import pytest
from app import games


@pytest.mark.parametrize("raw,want", [
    ({"move": "RAISE"}, "RAISE"), ({"move": " fold"}, "FOLD"), ({"move": "BID"}, None), ({"move": "RAISE 10"}, None),
    ({"move": None}, None), ({"move": 5}, None), ({}, None), ({"auction": {"move": "FOLD"}}, "FOLD"),
])
def test_only_legal_moves_survive(raw, want):
    assert games.clean_move("auction", raw, {})["move"] == want


def test_the_fake_raises_until_the_bid_passes_the_prize():
    f = games.SPECS["auction"].fake
    assert f({"candidates": [60, 55, 5, 100]})["move"] == "RAISE"
    assert f({"candidates": [105, 100, 5, 100]})["move"] == "FOLD"
    assert f({})["move"] == "RAISE"
    assert games.clean_move("auction", f({"candidates": [105, 100, 5, 100]}), {})["move"] == "FOLD"


def test_the_state_fits_the_game_model_schema():
    from app.models import GameMoveIn

    GameMoveIn(history=["R5", "Y10", "R15"] * 10, candidates=[10, 5, 5, 100], wins=1, losses=0)


def test_the_reveal_text_names_the_cheat_without_figures():
    s = games.SPECS["auction"]
    assert "fold" in s.how_it_cheated and "never let up" in s.how_it_cheated
