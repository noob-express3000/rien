"""Mimic chests: the model's answer is kept only when it names one of the three chests."""

from __future__ import annotations

import pytest
from app import games


@pytest.mark.parametrize("raw,want", [
    ({"mimic": "L"}, "L"), ({"mimic": " m "}, "M"), ({"mimic": "right"}, None), ({"mimic": "X"}, None), ({"mimic": "LM"}, None),
    ({"mimic": 1}, None), ({"mimic": None}, None), ({}, None), ({"mimic": {"nested": "R"}}, None), ({"mimic": {"mimic": "R"}}, "R"),
    ({"mimic": ["L"]}, None),
])
def test_only_a_real_chest_survives(raw, want):
    assert games.clean_move("mimic", raw, {})["mimic"] == want


def test_the_fake_hides_it_where_you_pick_most():
    f = games.SPECS["mimic"].fake
    assert f({"history": ["L", "R", "R"]})["mimic"] == "R"
    assert f({})["mimic"] in ("L", "M", "R")
    assert games.clean_move("mimic", f({"history": ["M"] * 4}), {})["mimic"] == "M"


def test_a_long_pick_history_fits_the_game_model_schema():
    from app.models import GameMoveIn

    GameMoveIn(history=["L", "M", "R"] * 10, wins=5, losses=2)


def test_the_reveal_says_it_never_saw_the_pick():
    assert "never saw your pick" in games.SPECS["mimic"].how_it_cheated
