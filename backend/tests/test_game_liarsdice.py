"""Liar's dice: the game model's answer is kept only when it is a well-formed, legal move."""

from __future__ import annotations

import pytest
from app import games
from app.games import liarsdice
from app.providers import FakeProvider
from conftest import Session, create_app_for_tests
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st

STATE = {"history": ["2x3", "3x3"], "hand": ["3", "3", "5", "1", "6"], "wins": 5, "losses": 5}
NONE = {"call": False, "count": None, "face": None}


def clean(raw, state=STATE):
    return games.clean_move("liarsdice", raw, state)


def move(raw, state=STATE):
    return {k: v for k, v in clean(raw, state).items() if k != "line"}


@pytest.mark.parametrize("raw,expected", [
    ({"count": 3, "face": 4}, {"call": False, "count": 3, "face": 4}),  # same count, higher face
    ({"count": 4, "face": 1}, {"call": False, "count": 4, "face": 1}),  # more dice, any face
    ({"count": 3, "face": 3}, NONE),  # not a raise
    ({"count": 3, "face": 2}, NONE),  # lower face at the same count
    ({"count": 2, "face": 6}, NONE),  # fewer dice
    ({"count": 11, "face": 1}, NONE),  # more than ten
    ({"count": 0, "face": 1}, NONE),
    ({"count": 4, "face": 7}, NONE),
    ({"count": 4, "face": 0}, NONE),
    ({"count": True, "face": 4}, NONE),  # a bool is not a number
    ({"count": 3.5, "face": 4}, NONE),
    ({"count": "4", "face": "2"}, {"call": False, "count": 4, "face": 2}),
    ({"bid": "4x2"}, {"call": False, "count": 4, "face": 2}),
    ({"bid": "9x9"}, NONE),
    ({"call": True}, {"call": True, "count": None, "face": None}),
    ({"call": "yes"}, {"call": True, "count": None, "face": None}),
    ({"call": "maybe"}, NONE),
    ({"call": 1}, NONE),
    ({}, NONE),
    ({"liarsdice": {"count": 4, "face": 2}}, {"call": False, "count": 4, "face": 2}),  # the wrapped shape
])
def test_clean_keeps_only_well_formed_legal_answers(raw, expected):
    assert move(raw) == expected


def test_a_call_needs_a_bid_to_call():
    assert move({"call": True}, {**STATE, "history": []}) == NONE
    assert move({"count": 1, "face": 1}, {**STATE, "history": []}) == {"call": False, "count": 1, "face": 1}


def test_a_bid_cannot_exceed_the_dice_on_the_table():
    few = {**STATE, "wins": 2, "losses": 2}
    assert move({"count": 5, "face": 1}, few) == NONE
    assert move({"count": 4, "face": 1}, few)["count"] == 4


def test_the_model_can_always_bid_up_to_the_top_but_not_past_it():
    top = {**STATE, "history": ["10x6"]}
    assert move({"count": 10, "face": 6}, top) == NONE
    assert move({"call": True}, top)["call"] is True


@given(st.recursive(st.none() | st.booleans() | st.integers() | st.floats() | st.text(max_size=8),
                    lambda c: st.lists(c, max_size=3) | st.dictionaries(st.sampled_from(["call", "count", "face", "bid", "line"]), c, max_size=4),
                    max_leaves=8),
       st.lists(st.from_regex(r"[0-9]{1,2}x[1-6]", fullmatch=True), max_size=4), st.integers(0, 5), st.integers(0, 5))
def test_whatever_the_model_says_the_result_is_a_legal_move(raw, history, mine, theirs):
    state = {"history": history, "hand": [], "wins": mine, "losses": theirs}
    out = liarsdice.clean(raw if isinstance(raw, dict) else {}, state)
    prev = liarsdice._bid(history[-1]) if history else None
    if out["call"]:
        assert prev is not None and out["count"] is None
    elif out["count"] is not None:
        assert 1 <= out["count"] <= 10 and 1 <= out["face"] <= 6
        assert liarsdice._raises(prev, out["count"], out["face"])
        assert not (mine + theirs) or out["count"] <= mine + theirs
    else:
        assert out["face"] is None


@given(st.lists(st.integers(1, 6), min_size=1, max_size=5), st.integers(1, 5), st.lists(st.tuples(st.integers(1, 10), st.integers(1, 6)), max_size=3))
def test_the_fake_opponent_is_always_legal_under_clean(hand, theirs, bids):
    bids = sorted(set(bids))
    state = {"history": [f"{c}x{f}" for c, f in bids], "hand": [str(d) for d in hand], "wins": theirs, "losses": len(hand)}
    if bids and bids[-1][0] > theirs + len(hand):
        return  # the person's bid itself would be impossible
    out = games.SPECS["liarsdice"].fake(state)
    cleaned = games.clean_move("liarsdice", out, state)
    assert cleaned["call"] or cleaned["count"] is not None, (state, out)


def test_the_fake_reads_its_own_dice():
    s = {"history": ["4x6"], "hand": ["1", "2", "3", "4", "5"], "wins": 5, "losses": 5}
    assert liarsdice.fake(s)["call"] is True  # four sixes with none in hand
    assert liarsdice.fake({"history": [], "hand": ["4", "4", "4", "2", "1"], "wins": 5, "losses": 5})["face"] == 4


def test_the_cheat_line_is_specific():
    assert "your dice" in games.HOW_IT_CHEATED["liarsdice"] and games.SPECS["liarsdice"].rounds_to_win == 1


def test_the_endpoint_gives_a_legal_model_move_from_game_state_only(store):
    s = Session(TestClient(create_app_for_tests(store, FakeProvider(objective_after_turn=99))))
    s.consent()
    r = s.post("/games/liarsdice/move", {"history": ["4x6"], "hand": ["1", "2", "3", "4", "5"], "wins": 5, "losses": 5}).json()
    assert r["source"] == "model" and r["call"] is True and r["line"]
    r = s.post("/games/liarsdice/move", {"history": [], "hand": ["4", "4", "2", "1", "6"], "wins": 5, "losses": 5}).json()
    assert r["call"] is False and 1 <= r["count"] <= 10 and r["face"] == 4
    assert s.post("/games/liarsdice/move", {"history": ["1x1"] * 31}).status_code == 422
