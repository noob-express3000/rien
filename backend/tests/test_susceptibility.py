"""Susceptibility: a model-read library.json concept that reorders the move shortlist (never the eligibility gate).

Owner: "regex is unreliable for inference", so nothing here is inferred by pattern. The model's read arrives in read_plan; these tests
cover what code does with it: closed vocabulary, confidence floor, quote check, bounded bonus, and unchanged rankings when it is absent.
Whether the live model reads messages correctly is measured by scripts/eval/susceptibility_live.py, not here."""

import json
from pathlib import Path

import pytest
from app import moves_lib, susceptibility
from app.board import Board, BoardChanges, apply_changes, for_prompt
from app.main import create_app
from app.models import EventType
from app.moves_lib import FAMILIES
from app.providers import FakeProvider
from app.readplan import ReadPlan
from app.susceptibility import CONCEPTS, MAX_BONUS, MAX_PENALTY, Susceptibility
from conftest import Session, make_settings
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
KNOW = ROOT / "knowledge"
FEATS = {"cares": 2, "cues": 2, "commitments": 1, "objections_open": 1, "open_threads": 1, "points": 2, "accepted": 1, "pushed_back": 1,
         "suspicion": 0.1, "warmth": 0.5, "turn": 6, "has_objective": 1, "has_sources": 1, "engagement_due": 0, "stance": 2,
         "probe_available": 0, "goading": 0, "cognition": 0.5, "consistency": 0.5}


def _lib():
    return moves_lib.load(KNOW)


def _short(lib, bonus=None, **kw):
    elig = lib.eligible(FEATS, "movement", set(FAMILIES))
    args = dict(k=24, situation_words=set(), recent_ids=[], family_value={}, prior={})
    return elig, lib.shortlist(elig, **{**args, **kw}, **({} if bonus is None else {"family_bonus": bonus}))


# ------------------------------------------------------------------ the vocabulary


def test_every_concept_is_a_real_library_topic_with_the_evidence_rating_recorded_here():
    topics = {t["id"]: t for t in json.loads((KNOW / "library.json").read_text())["topics"]}
    for cid, c in CONCEPTS.items():
        assert cid in topics and topics[cid]["evidence"] == c.evidence
        assert c.evidence in ("strong", "mixed")  # no "weak" topic steers a move
        assert c.boost and all(f in FAMILIES for f in (*c.boost, *c.damp))


def test_the_prompt_names_exactly_the_vocabulary():
    text = (ROOT / "prompts" / "read-plan.md").read_text()
    for cid in CONCEPTS:
        assert f"- {cid}:" in text
    assert '"susceptibility"' in text


# ------------------------------------------------------------------ parsing the model's field (drop, never raise)


@pytest.mark.parametrize("raw", [None, "groupthink", 3, [], {}, {"concept_id": "groupthink"}, {"confidence": 0.9},
                                 {"concept_id": "astrology", "confidence": 0.99, "evidence": "x"},
                                 {"concept_id": "power_posing", "confidence": 0.99, "evidence": "x"},  # a real topic, but "weak": not in the set
                                 {"concept_id": ["groupthink"], "confidence": 0.9}, {"concept_id": "groupthink", "confidence": "high"},
                                 {"concept_id": "groupthink", "confidence": True}, {"concept_id": "groupthink", "confidence": float("nan")},
                                 {"concept_id": "groupthink", "confidence": 0.49, "evidence": "x"}, {"concept_id": "groupthink", "confidence": -2}])
def test_malformed_unknown_or_low_confidence_reads_are_dropped(raw):
    assert susceptibility.lenient(raw) is None
    assert ReadPlan.parse({"susceptibility": raw, "candidates": []}).susceptibility is None  # and never costs the turn


def test_a_good_read_is_kept_normalised_and_clamped():
    r = susceptibility.lenient({"concept_id": " Sunk_Cost ", "confidence": 7, "evidence": "  I have put in too much  "})
    assert r == Susceptibility(concept_id="sunk_cost", confidence=1.0, evidence="I have put in too much")
    assert len(susceptibility.lenient({"concept_id": "conformity", "confidence": 0.8, "evidence": "x" * 999}).evidence) == 160


def test_a_bad_susceptibility_does_not_cost_the_rest_of_the_read_plan():
    rp = ReadPlan.parse({"susceptibility": {"concept_id": 5}, "tone": "WARMING",
                         "candidates": [{"move_id": "m1", "point": "p"}], "board_changes": {"warmth": 0.7}})
    assert rp.susceptibility is None and rp.board_changes.warmth == 0.7 and [c.move_id for c in rp.candidates] == ["m1"]


# ------------------------------------------------------------------ code checks on the model's claim


def test_the_quote_must_be_in_the_persons_message():
    read = Susceptibility(concept_id="sunk_cost", confidence=0.9, evidence="put in too much")
    assert susceptibility.accept(read, "I have PUT in, too much money.") == read  # case and punctuation do not matter
    assert susceptibility.accept(read, "I have put in far too much money.") is None  # a paraphrase or a different word does
    assert susceptibility.accept(read.model_copy(update={"evidence": ""}), "I have put in too much") is None  # no quote, no read
    assert susceptibility.accept(read, "something else entirely") is None
    assert susceptibility.accept(None, "anything") is None


def test_a_one_word_or_mid_word_quote_is_not_evidence():
    read = Susceptibility(concept_id="sunk_cost", confidence=0.9, evidence="the")
    assert susceptibility.accept(read, "I put in the money") is None  # one word
    assert susceptibility.accept(read.model_copy(update={"evidence": "put in"}), "I put in the money") is None  # two words
    assert susceptibility.accept(read.model_copy(update={"evidence": "in too muc"}), "I put in too much money") is None  # mid-word
    assert susceptibility.accept(read.model_copy(update={"evidence": "ut in too"}), "I put in too much money") is None  # mid-word start
    assert susceptibility.accept(read.model_copy(update={"evidence": "in too much"}), "I put in too much money") is not None


def test_apply_changes_keeps_a_checked_read_and_replaces_it_every_turn():
    read = Susceptibility(concept_id="conformity", confidence=0.8, evidence="odd one out")
    kw = dict(turn_number=2, participant_turns={1, 2}, sensitive=lambda t: False)
    b1 = apply_changes(Board(), BoardChanges(), message="I don't want to be the odd one out", susceptibility=read, **kw).board
    assert b1.susceptibility == read
    b2 = apply_changes(b1, BoardChanges(), message="ok, thanks for the chat", susceptibility=None, **kw).board
    assert b2.susceptibility is None  # nothing carries over
    b3 = apply_changes(b1, BoardChanges(), message="I did not say that at all", susceptibility=read, **kw).board
    assert b3.susceptibility is None  # a quote that is not in the message is thrown away


def test_the_model_cannot_write_a_read_through_board_changes_and_does_not_see_its_own_last_one():
    assert "susceptibility" not in BoardChanges.model_fields
    b = Board(susceptibility=Susceptibility(concept_id="reactance", confidence=0.9, evidence="x"))
    assert "susceptibility" not in for_prompt(b)
    assert "susceptibility" not in b.features(3)  # no move gates on it


def test_an_old_board_without_the_field_still_loads():
    d = Board().model_dump(mode="json")
    d.pop("susceptibility")
    assert Board.model_validate(d).susceptibility is None


# ------------------------------------------------------------------ the scoring term


def test_absent_or_empty_signal_leaves_every_ranking_byte_for_byte_unchanged():
    lib = _lib()
    at_floor = susceptibility.family_adjustments(Susceptibility(concept_id="groupthink", confidence=0.5, evidence="x"))
    under = susceptibility.family_adjustments(Susceptibility(concept_id="groupthink", confidence=0.3, evidence="x"))
    assert under == {} and set(at_floor.values()) == {0.0}
    for kw in ({}, {"family_value": {"SCARCITY": 0.3}}, {"recent_ids": ["rapport.mirror"] * 3}, {"situation_words": {"price", "think", "team"}},
               {"prior": {"RAPPORT": 0.4}}):
        elig = lib.eligible(FEATS, "movement", set(FAMILIES))
        args = {"k": 24, "situation_words": set(), "recent_ids": [], "family_value": {}, "prior": {}, **kw}
        base = [m.id for m in lib.shortlist(elig, **args)]  # the call as it was before this feature existed
        for none_like in (None, {}, under, at_floor, susceptibility.family_adjustments(None)):
            assert [m.id for m in lib.shortlist(elig, **args, family_bonus=none_like)] == base


def test_the_unchanged_ranking_is_not_just_internally_consistent_but_matches_a_pinned_sequence():
    """The test above only proves `shortlist()` behaves the same with and without `family_bonus=None` -- it would not catch a
    change to the pre-existing scoring terms (family_value, prior, overlap, novelty, backlash, evidence) made in the same change
    as this feature, since both sides of that comparison would use the new formula identically. This pins one fixed call's
    actual move ids, so a change to those terms shows up here even if the family_bonus wiring is otherwise untouched."""
    lib = _lib()
    elig = lib.eligible(FEATS, "movement", set(FAMILIES))
    ids = [m.id for m in lib.shortlist(elig, k=6, situation_words={"price", "deadline"}, recent_ids=["anchor.first_number"],
                                       family_value={"SCARCITY": 0.4}, prior={"ANCHOR": 0.2})]
    assert ids == ["scarce.exclusive_info", "scarce.real_turn_limit", "anchor.extreme_then_ask", "scarce.limited_scope",
                   "scarce.attention_is_limited", "anchor.ask_their_guess"], ids


def test_adjustment_scales_with_confidence_and_evidence_and_is_bounded():
    f = lambda cid, c: susceptibility.family_adjustments(Susceptibility(concept_id=cid, confidence=c, evidence="x"))  # noqa: E731
    assert f("conformity", 0.5) == {} or all(v == 0 for v in f("conformity", 0.5).values())
    assert 0 < f("conformity", 0.7)["SOCIAL_PROOF"] < f("conformity", 0.9)["SOCIAL_PROOF"] <= f("conformity", 1.0)["SOCIAL_PROOF"] == MAX_BONUS
    assert f("groupthink", 1.0)["SOCIAL_PROOF"] == pytest.approx(MAX_BONUS * 0.7)  # "mixed" counts for less
    r = f("reactance", 1.0)
    assert r["SOCRATIC"] == r["RAPPORT"] == MAX_BONUS and r["PERSISTENCE"] == r["SCARCITY"] == -MAX_PENALTY
    for cid in CONCEPTS:
        for c in (0.0, 0.5, 0.75, 1.0, 5.0):
            for fam, v in f(cid, min(c, 1.0)).items():
                assert fam in FAMILIES and -MAX_PENALTY <= v <= MAX_BONUS


@pytest.mark.parametrize("cid", sorted(CONCEPTS))
def test_a_confident_read_lifts_the_mapped_family_and_can_only_reorder_what_was_already_eligible(cid):
    lib = _lib()
    elig, base = _short(lib)
    bonus = susceptibility.family_adjustments(Susceptibility(concept_id=cid, confidence=0.95, evidence="x"))
    _, shifted = _short(lib, bonus=bonus)
    ids = {m.id for m in elig}
    assert {m.id for m in shifted} <= ids  # nothing outside the eligible set ever appears
    boost = set(CONCEPTS[cid].boost)
    top = lambda s: sum(1 for m in s[:10] if m.family in boost)  # noqa: E731
    assert top(shifted) >= top(base)
    assert [m.id for m in shifted] != [m.id for m in base]


def test_a_bonus_cannot_make_an_ineligible_move_legal():
    lib = _lib()
    allowed = set(FAMILIES) - {"SOCIAL_PROOF"}  # the honesty gates have closed this family
    elig = lib.eligible(FEATS, "movement", allowed)
    out = lib.shortlist(elig, k=24, situation_words=set(), recent_ids=[], family_value={}, prior={}, family_bonus={"SOCIAL_PROOF": MAX_BONUS})
    assert out and all(m.family != "SOCIAL_PROOF" for m in out)


def test_the_bonus_is_small_next_to_a_move_that_is_much_better_on_everything_else():
    lib = _lib()
    elig = lib.eligible(FEATS, "movement", set(FAMILIES))
    best = lib.shortlist(elig, k=1, situation_words=set(), recent_ids=[], family_value={"RAPPORT": 1.5}, prior={})[0]
    top = lib.shortlist(elig, k=1, situation_words=set(), recent_ids=[], family_value={"RAPPORT": 1.5}, prior={}, family_bonus={"SCARCITY": MAX_BONUS})[0]
    assert best.family == top.family == "RAPPORT"  # what has worked on THIS person still outranks the model's one-message read


# ------------------------------------------------------------------ the engine


def _chat(store, reads):
    """A chat whose read_plan returns reads[i] on turn i (None: no read), and records the family_bonus each shortlist was called with."""
    seen: list[dict | None] = []
    real = moves_lib.MoveLibrary.shortlist

    def spy(self, moves, **kw):
        seen.append(kw.get("family_bonus"))
        return real(self, moves, **kw)

    moves_lib.MoveLibrary.shortlist = spy
    p = FakeProvider(objective_after_turn=1)
    base = p.read_plan
    state = {"i": 0}

    def rp(ctx, board, shortlist, extras):
        out, u = base(ctx, board, shortlist, extras)
        read = reads[min(state["i"], len(reads) - 1)]
        state["i"] += 1
        return out.model_copy(update={"susceptibility": read}), u

    p.read_plan = rp
    s = Session(TestClient(create_app(make_settings(), store, p)))
    s.consent()
    return s, seen, spy, real


def test_the_read_from_one_turn_ranks_the_next_turns_shortlist_and_is_replaced_after(store):
    read = Susceptibility(concept_id="sunk_cost", confidence=0.9, evidence="already spent three years")
    s, seen, _, real = _chat(store, [read, None, None])
    try:
        s.say("I can't quit, I have already spent three years on it")
        s.say("so what do you think")
        s.say("ok")
    finally:
        moves_lib.MoveLibrary.shortlist = real
    assert not seen[0]  # nothing was read yet on the first turn
    assert seen[1] and set(seen[1]) == {"COMMITMENT"} and seen[1]["COMMITMENT"] > 0  # the read steers the second turn
    assert not seen[2]  # the second turn's read was null, so the third is unchanged: it does not linger
    boards = [e.payload["board"] for e in store.list_events(s.id) if e.event_type == EventType.BOARD]
    assert boards[0]["susceptibility"]["concept_id"] == "sunk_cost" and boards[1]["susceptibility"] is None


def test_a_read_whose_quote_is_not_in_the_message_never_reaches_the_shortlist(store):
    read = Susceptibility(concept_id="sunk_cost", confidence=0.99, evidence="words they never wrote")
    s, seen, _, real = _chat(store, [read])
    try:
        s.say("I like restoring old cars")
        s.say("and I like walking")
    finally:
        moves_lib.MoveLibrary.shortlist = real
    assert all(not b for b in seen)
