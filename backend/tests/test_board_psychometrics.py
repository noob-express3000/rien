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
    TRAIT_STEP,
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

# Ordinary sentences that contain words the first version of the inference fired on. Each must leave BOTH traits untouched, so loosening
# a regex back to a bare word (always, never, however, argument, study, logic, evidence, whatever, too long, could be wrong) fails here.
FALSE_POSITIVES = [
    "I always get up at six", "I never eat breakfast", "I always buy used", "I never finance",
    "However, I'm busy today", "although it was late we stayed", "I had an argument with my boss", "that argument is circular",
    "I study law at night", "I'm studying statistics for work", "the study group meets at noon", "the logic class is after lunch",
    "the evidence is mixed", "the statistics are shaky", "it's not logical to drive there", "the assumption was wrong",
    "whatever works", "the pitch was too long", "idk", "dunno", "gut feeling it'll be fine", "just vibes",
    "actually, you're right, the shop was shut", "I could be wrong about the date", "I was wrong about the bus time",
    "it broke because of the cold, and because nobody checked it",
    " ".join(["we went to the market and bought some bread and cheese and then walked home along the river"] * 2),  # long, plain
]
FILLERS = ["ok", "okay", "yeah", "fine", "sure", "k", "lol", "meh"]

COG_UP = [
    ("Therefore the premise fails.", 2), ("Walk me through how that works.", 1), ("I like to think things through before deciding.", 1),
    ("what's the mechanism there?", 1), ("Correlation is not causation, so the sample size matters.", 2),
    ("On the other hand, I question your assumptions.", 2),
]
COG_DOWN = ["tl;dr", "just tell me", "keep it simple", "short version please", "don't overthink it", "too complicated",
            "can't be bothered", "too much to read", "I don't want to think about it"]
CON_UP = ["as I said, no", "like I said before", "I already told you", "I still think it's wrong",
          "I stand by it", "sticking with my answer", "my mind is made up", "I've decided not to change my mind",
          "I haven't changed my mind", "I keep my word", "I promised myself I wouldn't give in", "earlier you said the opposite",
          "that contradicts what you said", "that's inconsistent", "what a hypocrite"]
CON_DOWN = ["I changed my mind", "you've convinced me", "I hadn't thought of that", "never thought of it that way",
            "on second thought, no", "I go back and forth"]


# Bare uses of "promised"/"decided"/"sticking with"/"inconsistent" are about an everyday plan, not a held opinion, and must not
# move the trait on their own (found in review: "I promised my kid pizza", "I've decided to get a dog", "I'm sticking with pizza
# for dinner" and "the wifi is inconsistent" all moved need_for_consistency before this list existed).
EVERYDAY_COMMITMENT_WORDS = [
    "I promised my kid pizza tonight", "I've decided to get a dog", "I'm sticking with pizza for dinner",
    "the wifi is inconsistent here", "I promised to call my mum later", "we decided to leave early",
    "the bus schedule is inconsistent this week",
    # "I still think X" where X is an ordinary factual claim, not a defended position (owner's 2026-12-02 audit pass:
    # the previous anchor list missed this one -- "I still think it's Tuesday" moved the trait exactly like "I still
    # think you're wrong" did, even though the first is just a claim about the day, not stance pressure).
    "I still think it is Tuesday", "I still think the bus leaves at five", "I still think it might rain later",
]


@pytest.mark.parametrize("text", ORDINARY + FALSE_POSITIVES + FILLERS + EVERYDAY_COMMITMENT_WORDS)
def test_ordinary_messages_leave_both_traits_alone(text):
    assert update_consistency(0.5, text) == 0.5 and update_cognition(0.5, text) == 0.5


def test_i_still_think_only_counts_as_a_defended_position_not_any_belief():
    """"I still think it's wrong"/"...you're wrong"/"...I'm right" are holding a stated position (CON_UP already covers
    "it's wrong"); a bare factual claim after "I still think" is not stance pressure and must not move the trait."""
    for text in ("I still think it's wrong", "I still think you're wrong", "I still think I'm right", "I still think that's wrong"):
        assert update_consistency(0.5, text) == pytest.approx(0.6), text
    for text in ("I still think it's Tuesday", "I still think the bus leaves at five"):
        assert update_consistency(0.5, text) == 0.5, text


def test_a_repeated_phrase_in_one_message_counts_as_one_unit_not_two():
    """findall() used to count every occurrence, so one message repeating a single phrase twice reached the two-unit
    gate alone -- the same bar a real session needs two SEPARATE messages (or two different phrases) to clear."""
    assert update_consistency(0.5, "I still think it's wrong. I still think it's wrong.") == pytest.approx(0.6)
    assert update_consistency(0.5, "as I said, as I said") == pytest.approx(0.6)
    # two DIFFERENT phrases in one message still reach the gate -- this is real, distinct evidence, unchanged
    assert update_consistency(0.5, "As I said, I still think it's wrong.") == pytest.approx(0.7)


def test_three_fillers_in_a_row_do_not_move_cognition():
    v = 0.5
    for t in ("ok", "yeah", "fine"):
        v = update_cognition(v, t)
    assert v == 0.5


def test_length_alone_is_not_evidence():
    assert update_cognition(0.5, " ".join(["word"] * 60)) == 0.5


@pytest.mark.parametrize("text,units", COG_UP)
def test_cognition_goes_up_one_step_per_unit(text, units):
    assert update_cognition(0.5, text) == pytest.approx(0.5 + TRAIT_STEP * units)


@pytest.mark.parametrize("text", COG_DOWN)
def test_cognition_goes_down_on_effort_avoidance(text):
    assert update_cognition(0.5, text) == pytest.approx(0.4)


@pytest.mark.parametrize("text", CON_UP)
def test_consistency_goes_up_on_commitment_language(text):
    assert update_consistency(0.5, text) == pytest.approx(0.6)


@pytest.mark.parametrize("text", CON_DOWN)
def test_consistency_goes_down_on_revising(text):
    assert update_consistency(0.5, text) == pytest.approx(0.4)


# every move gate sits at >=0.65 or <0.4 (cognition) / <0.4 (consistency); one unit from neutral must stay clear of all of them
@pytest.mark.parametrize("text", [t for t, u in COG_UP if u == 1] + COG_DOWN)
def test_one_unit_of_cognition_evidence_never_crosses_a_gate(text):
    v = update_cognition(0.5, text)
    assert 0.4 <= v < 0.65 and v != 0.5


@pytest.mark.parametrize("text", CON_UP + CON_DOWN)
def test_one_unit_of_consistency_evidence_never_crosses_a_gate(text):
    v = update_consistency(0.5, text)
    assert 0.4 <= v < 0.65 and v != 0.5


def test_two_units_are_needed_to_reach_a_gate():
    assert update_consistency(update_consistency(0.5, "as I said, no"), "I stand by it") >= 0.65
    assert update_cognition(update_cognition(0.5, "just tell me"), "keep it simple") < 0.4


def test_steps_are_capped_per_message_and_values_stay_in_zero_one():
    heavy = "as I said, I already told you, I stand by it, my mind is made up"
    assert update_consistency(0.5, heavy) == pytest.approx(0.7)  # capped at two units
    assert update_consistency(0.95, heavy) == 1.0 and update_consistency(0.1, "I changed my mind, you've convinced me") == 0.0
    v = 0.5
    for _ in range(10):
        v = update_cognition(v, "tl;dr, just tell me")
    assert v == 0.0
    for _ in range(10):
        v = update_cognition(v, "therefore correlation is not causation")
    assert v == 1.0


def test_repeated_steps_stay_rounded_so_threshold_tests_are_exact():
    v = 0.5
    for _ in range(3):
        v = update_cognition(v, "keep it simple")
    assert v == 0.2 and update_cognition(0.5, "keep it simple") == 0.4  # not 0.30000000000000004 / 0.39999999999999997


def test_traits_do_not_decay_on_an_ordinary_turn():
    assert update_cognition(0.8, "I like my diesel cars") == 0.8 and update_consistency(0.2, "hello") == 0.2


def test_opposite_evidence_in_one_message_cancels():
    assert update_consistency(0.5, "as I said, I changed my mind") == 0.5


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
    b = _apply(Board(), "As I said, therefore I still think so.")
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
    assert len(lib) == len(raw) == 174 and set(lib.moves) >= NEW_IDS  # a move failing validation is dropped silently, so count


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
    s.say("As I said, I stand by that. Therefore the premise fails.")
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
    for text in ("As I said, therefore I still think so.", "tl;dr, just tell me", "hello", ""):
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


def test_measurement_eligibility_changes_only_where_a_trait_reached_a_gate_and_controls_stay_neutral():
    rows = _measure()
    assert len(rows) == 40
    for r in rows:
        if r["group"] == "ordinary (control)":
            assert (r["cognition"], r["consistency"], r["added"], r["removed"]) == (0.5, 0.5, 0, 0), r
        else:
            crossed = max(r["cognition"], r["consistency"]) >= 0.65 or min(r["cognition"], r["consistency"]) < 0.4
            assert (r["added"] + r["removed"] > 0) == crossed, r
    hit = [r for r in rows if r["group"] != "ordinary (control)" and (r["cognition"], r["consistency"]) != (0.5, 0.5)]
    assert len(hit) >= 14  # the intended transcripts do move a trait; most of those that do not carry a single unit or only fillers


def test_the_committed_moves_json_is_exactly_what_build_moves_generates():
    """knowledge/moves.json is generated; the other tests read the committed file, so pin it to the generator's output."""
    spec = importlib.util.spec_from_file_location("build_moves", ROOT / "scripts" / "build_moves.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # imports only: the write sits under __main__
    text = json.dumps({"version": 1, "note": "Persuasion move library for engine v2. Built by scripts/build_moves.py; edit there.",
                       "moves": mod.MOVES}, indent=1, ensure_ascii=False) + "\n"
    assert text == (KNOW / "moves.json").read_text(), "run: python scripts/build_moves.py"
