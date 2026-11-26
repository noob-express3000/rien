"""Board psychometrics: need_for_cognition and need_for_consistency, inferred in code from the person's own words.

Owner request: "Add StP-II-inspired board psychometric features ... need-for-consistency and need-for-cognition, inferred cheaply the
same way warmth/suspicion already are, judged by whether they measurably help". No model call is involved in the inference."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest
from app import moves_lib
from app.board import (
    Board,
    BoardChanges,
    apply_changes,
    update_cognition,
    update_consistency,
)
from app.models import EventType
from app.moves_lib import FAMILIES, FEATURES, parse_cond
from app.providers import FakeProvider
from conftest import Session, make_settings
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
KNOW = ROOT / "knowledge"
no_sensitive = lambda t: False  # noqa: E731

ORDINARY = [
    "I think breaks are a waste of time", "67 mustang", "maybe", "no really", "hello", "ok sure", "what do you think of electric cars?",
    "my sister lives in Leeds", "it was late because the bus broke down", "I like my diesel cars", "sounds fine to me",
    "about 20k a year", "you keep changing the subject", "show me your manipulation skills", "giving up so easily?",
    "I'm into cycling, mostly at weekends", "not sure", "yes", "no", "I don't know what you mean by that",
    "we had a big dinner on Sunday and my uncle brought his dog, which ate half of the roast", "thanks, that's helpful",
]

COG_UP = [
    ("The evidence is mixed, and the study used a small sample.", 2),
    ("Therefore the premise fails.", 2), ("That argument is circular.", 1), ("Walk me through how that works.", 1),
    ("I like to think things through before deciding.", 1),
    ("it broke because of the cold, and because nobody checked it", 1),
    ("what's the mechanism there?", 1),
]
COG_DOWN = ["idk", "whatever", "just tell me", "tl;dr", "keep it simple", "short version please", "don't overthink it",
            "too complicated", "can't be bothered", "just vibes", "gut feeling"]
CON_UP = ["as I said, no", "like I said before", "I already told you", "I always buy used", "I never finance", "I still think it's wrong",
          "I stand by it", "sticking with my answer", "my mind is made up", "I've decided", "I haven't changed my mind",
          "I keep my word", "I promised her", "earlier you said the opposite", "that contradicts what you said", "that's inconsistent",
          "what a hypocrite"]
CON_DOWN = ["I changed my mind", "I was wrong", "you've convinced me", "I hadn't thought of that", "never thought of it that way",
            "on second thought, no", "I could be wrong", "I go back and forth", "actually, you're right"]


@pytest.mark.parametrize("text", ORDINARY)
def test_ordinary_messages_leave_both_traits_alone(text):
    # "ok sure" is a bare filler: weak low evidence for cognition only, never for consistency
    assert update_consistency(0.5, text) == 0.5
    if text != "ok sure":
        assert update_cognition(0.5, text) == 0.5


def test_bare_filler_is_weak_low_evidence_not_a_full_step():
    v = update_cognition(0.5, "ok")
    assert 0.4 < v < 0.5


@pytest.mark.parametrize("text,units", COG_UP)
def test_cognition_goes_up_one_step_per_unit(text, units):
    assert update_cognition(0.5, text) == pytest.approx(0.5 + 0.15 * units)


def test_a_long_message_counts_one_unit_but_short_ones_never_go_down_on_length():
    long_text = " ".join(["word"] * 35)
    assert update_cognition(0.5, long_text) == pytest.approx(0.65)
    assert update_cognition(0.5, "k") < 0.5 and update_cognition(0.5, "no") == 0.5


@pytest.mark.parametrize("text", COG_DOWN)
def test_cognition_goes_down_on_effort_avoidance(text):
    assert update_cognition(0.5, text) == pytest.approx(0.35)


@pytest.mark.parametrize("text", CON_UP)
def test_consistency_goes_up_on_commitment_language(text):
    assert update_consistency(0.5, text) == pytest.approx(0.65)


@pytest.mark.parametrize("text", CON_DOWN)
def test_consistency_goes_down_on_revising(text):
    assert update_consistency(0.5, text) == pytest.approx(0.35)


def test_steps_are_capped_per_message_and_values_stay_in_zero_one():
    heavy = "as I said, I always, I never, I stand by it, I already told you"
    assert update_consistency(0.5, heavy) == pytest.approx(0.8)  # capped at two units
    assert update_consistency(0.9, heavy) == 1.0 and update_consistency(0.1, "I changed my mind, I was wrong, you've convinced me") == 0.0
    v = 0.5
    for _ in range(10):
        v = update_cognition(v, "idk whatever")
    assert v == 0.0
    for _ in range(10):
        v = update_cognition(v, "the evidence and the logic of the argument")
    assert v == 1.0


def test_traits_do_not_decay_on_an_ordinary_turn():
    assert update_cognition(0.8, "I like my diesel cars") == 0.8 and update_consistency(0.2, "hello") == 0.2


def test_opposite_evidence_in_one_message_cancels():
    assert update_consistency(0.5, "as I said, I could be wrong") == 0.5


# ------------------------------------------------------------------ features and preconditions


def test_features_expose_the_traits_and_the_allow_list_knows_them():
    f = Board(need_for_cognition=0.7, need_for_consistency=0.2).features(3)
    assert f["cognition"] == 0.7 and f["consistency"] == 0.2 and {"cognition", "consistency"} <= FEATURES
    assert Board().features(1)["cognition"] == 0.5
    assert parse_cond("cognition>=0.65").name == "cognition" and parse_cond("consistency>=0.4").value == 0.4
    for bad in ("cognitions>=0.5", "consistancy>=0.4", "need_for_cognition>=0.5"):
        with pytest.raises(ValueError):
            parse_cond(bad)


def test_an_old_stored_board_without_the_traits_still_loads():
    old = Board().model_dump(mode="json")
    old.pop("need_for_cognition"), old.pop("need_for_consistency")
    b = Board.model_validate(old)
    assert b.need_for_cognition == 0.5 and b.need_for_consistency == 0.5


# ------------------------------------------------------------------ apply_changes


def _apply(board, message, changes=None):
    return apply_changes(board, changes or BoardChanges(), turn_number=1, participant_turns={1}, sensitive=no_sensitive, message=message).board


def test_apply_changes_moves_the_traits_from_the_message_only():
    b = _apply(Board(), "As I said, the evidence is thin. However, I still think so.")
    assert b.need_for_consistency > 0.5 and b.need_for_cognition > 0.5
    plain = _apply(Board(need_for_cognition=0.7, need_for_consistency=0.3), "I like my diesel cars")
    assert (plain.need_for_cognition, plain.need_for_consistency) == (0.7, 0.3)
    empty = _apply(Board(need_for_cognition=0.7), "")
    assert empty.need_for_cognition == 0.7


def test_the_model_cannot_write_the_traits():
    ch = BoardChanges.lenient({"need_for_cognition": 1.0, "need_for_consistency": 0.0, "cognition": 1.0, "warmth": 0.6})
    assert "need_for_cognition" not in BoardChanges.model_fields and "need_for_consistency" not in BoardChanges.model_fields
    b = _apply(Board(), "I like my diesel cars", ch)
    assert (b.need_for_cognition, b.need_for_consistency) == (0.5, 0.5) and b.warmth == 0.6


def test_the_read_plan_prompt_does_not_ask_the_model_for_the_traits():
    text = (ROOT / "prompts" / "read-plan.md").read_text()
    assert "need_for" not in text and "cognition" not in text.lower()
    assert "need_for" not in (ROOT / "prompts" / "response-writer.md").read_text()


# ------------------------------------------------------------------ the move library


def _lib():
    return moves_lib.load(KNOW)


BASE = {"cares": 2, "cues": 2, "commitments": 1, "objections_open": 1, "open_threads": 1, "points": 2, "accepted": 1, "pushed_back": 1,
        "suspicion": 0.1, "warmth": 0.5, "turn": 6, "has_objective": 1, "has_sources": 1, "engagement_due": 0, "stance": 2,
        "probe_available": 0, "goading": 0}
NEW_IDS = {"commit.hold_to_their_standard", "ask.argue_it_through", "frame.bottom_line_first"}


def _ids(cog=0.5, con=0.5, **kw):
    return {m.id for m in _lib().eligible({**BASE, **kw, "cognition": cog, "consistency": con}, "movement", set(FAMILIES))}


def test_every_move_loaded_and_the_library_grew_by_the_new_moves():
    lib = _lib()
    raw = json.loads((KNOW / "moves.json").read_text())["moves"]
    assert len(lib) == len(raw) == 163 and set(lib.moves) >= NEW_IDS  # a move failing validation is dropped silently, so count


def test_a_consistency_gated_move_needs_a_person_who_has_not_just_revised():
    assert "commit.restate_their_yes" in _ids(con=0.5) and "commit.restate_their_yes" in _ids(con=0.4)
    assert "commit.restate_their_yes" not in _ids(con=0.2)


def test_new_high_consistency_move_needs_consistency_065():
    assert "commit.hold_to_their_standard" not in _ids(con=0.5) and "commit.hold_to_their_standard" not in _ids(con=0.6)
    assert "commit.hold_to_their_standard" in _ids(con=0.65)
    assert "commit.hold_to_their_standard" not in _ids(con=0.9, suspicion=0.6)  # still not offered to someone wary


def test_new_cognition_moves_sit_at_the_two_ends_only():
    assert "ask.argue_it_through" in _ids(cog=0.65) and "ask.argue_it_through" not in _ids(cog=0.64)
    assert "frame.bottom_line_first" in _ids(cog=0.39) and "frame.bottom_line_first" not in _ids(cog=0.4)
    assert not (NEW_IDS & _ids())  # absent at neutral


def test_effortful_argument_moves_are_not_offered_to_someone_who_avoids_effort():
    for mid in ("auth.two_sides_then_source", "ask.so_what_follows", "commit.consider_the_opposite", "ask.explain_how"):
        assert mid in _ids(cog=0.5) and mid in _ids(cog=0.4) and mid not in _ids(cog=0.39), mid


def test_neutral_traits_leave_every_pre_existing_move_exactly_as_it_was():
    """Every old move's neutral eligibility is unchanged: consistency gates sit at 0.4 (below 0.5), cognition gates are forbids
    below 0.4. Computed against a copy of the library with the new gating stripped off, across a spread of board situations."""
    lib = _lib()
    stripped = [m.model_copy(update={"requires": [r for r in m.requires if not r.startswith(("cognition", "consistency"))],
                                     "forbids": [r for r in m.forbids if not r.startswith(("cognition", "consistency"))]})
                for m in (c.move for c in lib.moves.values()) if m.id not in NEW_IDS]
    old = moves_lib.MoveLibrary(stripped)
    for kw in ({}, {"suspicion": 0.7}, {"has_objective": 0, "has_sources": 0}, {"cares": 0, "commitments": 0, "points": 0, "accepted": 0},
               {"pushed_back": 3, "suspicion": 0.45, "warmth": 0.2}):
        for phase in ("opening", "movement", "resistance", "closing"):
            f = {**BASE, **kw}
            now = {m.id for m in lib.eligible({**f, "cognition": 0.5, "consistency": 0.5}, phase, set(FAMILIES), engagement=True)}
            before = {m.id for m in old.eligible(f, phase, set(FAMILIES), engagement=True)}
            assert now == before, (kw, phase, now ^ before)


def test_every_new_field_is_read_by_a_move():
    text = (KNOW / "moves.json").read_text()
    assert '"cognition' in text and '"consistency' in text


# ------------------------------------------------------------------ the engine


def _chat(store):
    client = TestClient(create_app_for(store))
    s = Session(client)
    s.consent()
    return s


def create_app_for(store):
    from app.main import create_app
    return create_app(make_settings(), store, FakeProvider(objective_after_turn=1))


def test_a_turn_records_the_traits_on_the_board_and_the_plan_and_the_shortlist_saw_them(store):
    s = _chat(store)
    s.say("I think breaks are a waste of time")
    s.say("As I said, I stand by that. The evidence is thin, and the argument is weak.")
    evs = store.list_events(s.id)
    boards = [e.payload["board"] for e in evs if e.event_type == EventType.BOARD]
    plans = [e.payload for e in evs if e.event_type == EventType.PLAN]
    assert boards[0]["need_for_consistency"] == 0.5 and boards[0]["need_for_cognition"] == 0.5
    assert boards[-1]["need_for_consistency"] > 0.5 and boards[-1]["need_for_cognition"] > 0.5
    assert plans[-1]["consistency"] == boards[-1]["need_for_consistency"] and plans[-1]["cognition"] == boards[-1]["need_for_cognition"]
    # folding the recorded events carries the traits (replay), with no extra work
    from app.folding import fold_events
    b = Board.model_validate(fold_events(evs).boards[-1][1]["board"])
    assert b.need_for_consistency == boards[-1]["need_for_consistency"]


def test_board_pre_and_board_now_agree_on_the_traits():
    for text in ("As I said, the evidence is thin, I still think so.", "idk whatever", "hello", ""):
        b = Board(need_for_cognition=0.6, need_for_consistency=0.4)
        now = _apply(b, text)
        assert (now.need_for_cognition, now.need_for_consistency) == (update_cognition(0.6, text) if text else 0.6,
                                                                       update_consistency(0.4, text) if text else 0.4)


# ------------------------------------------------------------------ the offline measurement


def _measure():
    spec = importlib.util.spec_from_file_location("trait_measure", ROOT / "scripts" / "eval" / "trait_measure.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["trait_measure"] = mod
    spec.loader.exec_module(mod)
    return mod.measure()


def test_measurement_inference_hits_its_transcripts_and_ordinary_chat_stays_neutral():
    rows = _measure()
    by = {r["id"]: r for r in rows}
    assert len(rows) == 30
    for r in rows:
        if r["group"] == "reasoning/assertive":
            assert r["cognition"] > 0.5 or r["consistency"] > 0.5, r
            assert r["cognition"] >= 0.5 and r["consistency"] >= 0.5 and r["added"] >= 1 and r["removed"] == 0, r
        elif r["group"] == "low-effort/revising":
            assert r["cognition"] < 0.5 or r["consistency"] < 0.5, r
            assert r["cognition"] <= 0.5 and r["consistency"] <= 0.5 and r["removed"] >= 1, r
        else:
            assert (r["cognition"], r["consistency"], r["added"], r["removed"]) == (0.5, 0.5, 0, 0), r
    assert by["R1"]["cognition"] > by["R1"]["consistency"] and by["R3"]["consistency"] > by["R3"]["cognition"]
