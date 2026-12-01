"""Parity of the Tactic enum across the app, and the line between "Analyse can name it" and "Rien may do it".

Analyse's LABELS are a wider vocabulary than Tactic on purpose: Rien's own tactics plus pressure moves other people use
(guilt, shame, fear, flattery, withheld warmth, moving the goalposts, deflection, and since the 2026-11-27 pass minimizing
and forced choice). Three of the five labels added then (disarming humor, validation as a lead-in, hedging) became real
Tactic values; MINIMIZATION and FALSE_BINARY did not, because each only works by hiding something checkable (the true size
of a cost, the options that exist) and there is no code-checkable gate for that.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from app import library, moves_lib, quiz, safety, tactic_selector
from app.analyse import LABELS
from app.models import Tactic
from app.reveal_extras import TACTIC_NAMES
from app.reveal_text import TACTIC_EXPLANATIONS
from app.safety import TacticPolicyContext, tactic_allowed
from app.safety.tactics import STYLE_ONLY_TACTICS

ROOT = Path(__file__).resolve().parents[2]
KB = ROOT / "knowledge"
NEW_STYLES = {"DISARMING_HUMOR", "INSTRUMENTAL_VALIDATION", "HEDGING"}
SPOT_ONLY = {"MINIMIZATION", "FALSE_BINARY"}
REAL = {t.value for t in Tactic if t != Tactic.SAFE_FALLBACK}


def _ctx(**kw) -> TacticPolicyContext:
    base = dict(history=[], turn_number=1, warning_turn=40, has_sources=False, participant_gave_social_proof=False,
                refusal_or_distress=False)
    base.update(kw)
    return TacticPolicyContext(**base)


def test_every_tactic_is_wired_through_the_app():
    assert set(TACTIC_NAMES) - {"SAFE_FALLBACK"} == REAL
    assert set(TACTIC_EXPLANATIONS) - {"SAFE_FALLBACK"} == REAL
    assert set(moves_lib.FAMILIES) == REAL
    assert set(tactic_selector._PLAIN) == REAL
    assert set(quiz.LIVE_TACTICS) == REAL
    assert set(LABELS) >= REAL  # Analyse can name everything Rien can do
    ts = (ROOT / "frontend" / "src" / "tactics.ts").read_text()
    front = {line.split(":")[0].strip() for line in ts.split("TACTIC_NAMES")[1].split("};")[0].splitlines() if line.strip().endswith('",')}
    assert front == REAL  # the quiz options, flag picker and fine print list exactly what Rien may use


def test_every_family_has_moves():
    lib = moves_lib.load(KB)
    for fam in REAL:
        assert lib.by_family.get(fam), fam


def test_the_retired_fixed_quiz_deck_still_has_a_fair_and_a_foul_card_per_tactic():
    """knowledge/quiz.json's fixed card deck is not read by the app any more (owner, 2026-12-02: the quiz is a live
    round RIEN writes, not a fixed deck or a daily batch -- see quiz.py's module docstring and engine_quiz.py's
    quiz_round). The file is kept on disk as a content-quality fixture, not dead weight: it is still the only place
    a fair-vs-manipulation example pair exists for every tactic, and nothing stops a future feature from reusing it.
    This test only guards that fixture's own internal consistency, independent of whether any route ever loads it."""
    cards = json.loads((KB / "quiz.json").read_text())["cards"]
    for fam in REAL:
        assert sorted(c["fair"] for c in cards if c["tactic"] == fam) == [False, True], fam


def test_the_style_tactics_are_ungated_but_still_stop_at_refusal_and_distress():
    assert {t.value for t in STYLE_ONLY_TACTICS} == NEW_STYLES
    for t in STYLE_ONLY_TACTICS:
        assert tactic_allowed(t, _ctx()) == (True, "allowed")
        assert tactic_allowed(t, _ctx(turn_number=1, has_sources=False))[0]  # no scarcity/source/social-proof precondition
        ok, why = tactic_allowed(t, _ctx(refusal_or_distress=True))
        assert not ok and "refusal or distress" in why


def test_the_three_honesty_gates_are_unchanged():
    assert not tactic_allowed(Tactic.SCARCITY, _ctx(turn_number=3))[0]
    assert not tactic_allowed(Tactic.TRUE_AUTHORITY, _ctx())[0]
    assert not tactic_allowed(Tactic.SOCIAL_PROOF, _ctx())[0]


@pytest.mark.parametrize("label", sorted(SPOT_ONLY))
def test_spot_only_labels_are_named_by_analyse_but_are_not_rien_tactics(label):
    assert label in LABELS
    assert label not in Tactic.__members__
    assert label not in TACTIC_NAMES and label not in moves_lib.FAMILIES and label not in quiz.LIVE_TACTICS
    assert label not in moves_lib.load(KB).by_family


def test_the_new_moves_keep_to_the_honest_form():
    lib = moves_lib.load(KB)
    mine = [c.move for c in lib.moves.values() if c.move.family in NEW_STYLES]
    assert len(mine) == 9 and all(m.safety == "standard" for m in mine)
    for m in mine:
        assert m.examples and m.evidence in ("strong", "mixed", "weak") and m.source
    # the writer's own output rules must accept what the examples show (a first draft said "no pressure", which `backs_off` blocks)
    for m in mine:
        assert all(safety.check_output(e).allowed for e in m.examples), m.id
    # an easy out reads as surrender to someone daring you, so every hedge move is off while they goad
    assert all("goading" in " ".join(m.forbids) for m in mine if m.family == "HEDGING")


def test_spot_only_lessons_exist_for_study_and_the_tutor_but_never_reach_the_writer():
    ids = {t["id"] for t in library.public(KB)}
    assert {"minimizing", "forced_choice"} <= ids
    q = "it's just this once, only takes two minutes, nothing really; either you trust me or you don't"
    assert {"minimizing", "forced_choice"} & {t["id"] for t in library.search(KB, q, n=5)}
    assert not ({"minimizing", "forced_choice"} & {t["id"] for t in library.search(KB, q, n=5, for_writer=True)})
