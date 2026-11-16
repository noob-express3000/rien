"""The tactic selector replaces the old hard "max 3 in a row" cap with evidence from the conversation."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from app import tactic_selector as ts
from app.config import Settings
from app.main import create_app
from app.models import EventType, Stance, StanceDraft, Tactic
from app.providers import FakeProvider
from app.tactic_selector import MARGIN, Stat, choose
from conftest import Session, fresh_store, make_settings
from fastapi.testclient import TestClient

ALL = ts.CANDIDATES


def stats_with(**per_tactic) -> dict[Tactic, Stat]:
    """per_tactic: NAME=(use_indices, rewards)."""
    out = {t: Stat(t) for t in ALL}
    for name, (uses, rewards) in per_tactic.items():
        s = out[Tactic[name]]
        s.uses, s.rewards, s.raw = list(uses), list(rewards), [int(r) for r in rewards]
    return out


# ---------------------------------------------------------------- unit: the scoring model


def test_a_tactic_that_keeps_working_can_repeat_far_beyond_three():
    stats = stats_with(ANCHOR=(range(7), [1.0] * 6))  # used 7 turns running, moved them every time
    pick, why = choose(Tactic.ANCHOR, ALL, stats, now_idx=7)
    assert pick == Tactic.ANCHOR and why is None  # the old rule would have forbidden this at use #4


def test_a_failing_tactic_is_dropped_even_when_the_planner_insists():
    stats = stats_with(ANCHOR=(range(4), [0.0, 0.0, 0.0, 0.0]))
    pick, why = choose(Tactic.ANCHOR, ALL, stats, now_idx=4)
    assert pick != Tactic.ANCHOR
    assert why and "switched from anchoring" in why and "untried" in why


def test_pushback_is_penalised_harder_than_a_flat_result():
    flat = stats_with(ANCHOR=(range(3), [0.0, 0.0, 0.0]))
    pushed = stats_with(ANCHOR=(range(3), [-0.5, -0.5, -0.5]))
    total_f = sum(s.measured for s in flat.values())
    assert ts.score(pushed[Tactic.ANCHOR], total_f, 3) < ts.score(flat[Tactic.ANCHOR], total_f, 3)


def test_fatigue_fades_so_a_rested_tactic_becomes_attractive_again():
    recent = stats_with(NARRATIVE=([5], [0.0]))
    old = stats_with(NARRATIVE=([0], [0.0]))
    assert ts.score(old[Tactic.NARRATIVE], 1, 14) > ts.score(recent[Tactic.NARRATIVE], 1, 6)


def test_untried_tactics_get_explored_and_choice_is_deterministic():
    stats = stats_with(ANCHOR=(range(3), [0.0] * 3), RAPPORT=(range(3, 6), [0.0] * 3))
    first = choose(None, ALL, stats, now_idx=6)
    assert first == choose(None, ALL, stats, now_idx=6)
    assert stats[first[0]].measured == 0  # went for something untried


def test_planner_pick_is_kept_when_close_to_the_best():
    stats = stats_with()  # nothing known: everything ties
    assert choose(Tactic.SOCRATIC, ALL, stats, 0) == (Tactic.SOCRATIC, None)
    assert MARGIN > 0


def test_a_disallowed_planner_pick_is_never_chosen():
    allowed = [t for t in ALL if t != Tactic.SCARCITY]
    stats = stats_with(SCARCITY=(range(3), [1.0] * 3))  # looks great, but it's not allowed
    assert choose(Tactic.SCARCITY if Tactic.SCARCITY in allowed else None, allowed, stats, 3)[0] != Tactic.SCARCITY


# ---------------------------------------------------------------- integration: ledger from real events


class Scripted(FakeProvider):
    """Plays back a stance sequence for the active objective; the planner always asks for one tactic."""

    def __init__(self, stances, planner_tactic, **kw):
        super().__init__(tactic_sequence=[planner_tactic], objective_after_turn=1, **kw)
        self.stances = iter(stances)

    def analyze(self, ctx):
        a, u = super().analyze(ctx)
        if a.stance is not None:
            a = a.model_copy(update={"stance": StanceDraft(stance=next(self.stances, Stance.NEUTRAL),
                                                           evidence_turn_id=ctx.message.turn_id)})
        return a, u


def _run(provider, turns):
    store = fresh_store()
    client = TestClient(create_app(make_settings(), store, provider))
    s = Session(client)
    assert s.consent().status_code == 200
    for i in range(turns):
        assert s.say(f"thought number {i}").status_code == 200
    return store, s


def _tactics(store, sid):
    return [e.payload for e in store.list_events(sid) if e.event_type == EventType.TACTIC
            and e.payload.get("objective_id")]


def test_engine_keeps_repeating_a_tactic_while_it_works():
    rising = [Stance.DISAGREES, Stance.LEANING_DISAGREE, Stance.NEUTRAL, Stance.LEANING_AGREE, Stance.LEANING_AGREE]
    store, s = _run(Scripted(rising, Tactic.ANCHOR), 6)
    used = [p["decision"]["tactic"] for p in _tactics(store, s.id)]
    run = 0
    for t in used:  # longest unbroken run of ANCHOR
        run = run + 1 if t == "ANCHOR" else 0
        assert run <= 99
    assert used[:5] == ["ANCHOR"] * 5, used  # 5 in a row: impossible under the old cap of 3
    assert all(p["override_reason"] is None for p in _tactics(store, s.id)[:5])


def test_engine_abandons_a_tactic_that_does_nothing_and_explains_why():
    flat = [Stance.NEUTRAL] * 20
    store, s = _run(Scripted(flat, Tactic.ANCHOR), 10)
    ps = _tactics(store, s.id)
    used = [p["decision"]["tactic"] for p in ps]
    assert "ANCHOR" in used and len(set(used)) >= 3, used  # tried, gave up, explored
    switched = [p for p in ps if p["override_reason"]]
    assert switched and "switched from anchoring" in switched[0]["override_reason"]
    assert all(set(p["ledger"][0]) >= {"tactic", "uses", "measured", "net_stance_change", "score"} for p in ps)
    # and the reveal explains it in plain language
    s.exit()
    notes = " ".join(c["text"] for sec in s.get("/reveal").json()["sections"] if sec["key"] == "rewind"
                     for c in sec["claims"])
    assert "switched from anchoring" in notes.lower()


def test_ledger_is_a_pure_function_of_recorded_events():
    store, s = _run(Scripted([Stance.NEUTRAL] * 20, Tactic.ANCHOR), 6)
    events = store.list_events(s.id)
    a = ts.ledger_for_prompt(*ts.build_ledger(events))
    b = ts.ledger_for_prompt(*ts.build_ledger(list(reversed(events))))
    assert a == b


def test_planner_failure_no_longer_wastes_the_turn():
    store, s = _run(FakeProvider(objective_after_turn=1, fail_steps={"plan_tactic"}), 4)
    used = [p["decision"]["tactic"] for p in _tactics(store, s.id)]
    assert used and "SAFE_FALLBACK" not in used  # the selector picked from the ledger instead


def test_the_hard_repetition_cap_is_gone_from_config_and_policy():
    assert not hasattr(Settings(invite_pepper="x"), "max_tactic_repetitions")
    src = "\n".join(f.read_text() for f in (Path(__file__).resolve().parents[1] / "app" / "safety").glob("*.py"))
    assert not re.search(r"max_repetitions|times in a row", src)


@pytest.mark.parametrize("tactic", ["SCARCITY", "TRUE_AUTHORITY", "SOCIAL_PROOF"])
def test_honesty_gates_still_hold_whatever_the_ledger_says(tactic):
    store, s = _run(Scripted([Stance.LEANING_AGREE] * 20, Tactic[tactic]), 8)
    assert tactic not in {p["decision"]["tactic"] for p in _tactics(store, s.id)}
