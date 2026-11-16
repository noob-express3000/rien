"""The objective catalogue (DECISIONS #50): vetted items, scoring, probe -> read -> pick, ladder, reveal, consent."""

from __future__ import annotations

from pathlib import Path

import pytest
from app import safety
from app.catalogue import Catalogue
from app.models import EventType, ObjectiveDraft
from app.providers import FakeProvider
from conftest import Session, make_settings
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
CAT = Catalogue(ROOT / "knowledge")


def test_the_catalogue_loads_and_ids_are_unique_and_ladders_resolve():
    assert len(CAT.items) >= 25
    ids = [i.id for i in CAT.items]
    assert len(ids) == len(set(ids))
    assert all(i.next is None or CAT.get(i.next) for i in CAT.items)
    assert all(i.probe.strip() and i.keywords and i.tactics for i in CAT.items)


@pytest.mark.parametrize("item", CAT.items, ids=lambda i: i.id)
def test_every_catalogue_item_passes_the_objective_policy(item):
    d = ObjectiveDraft(statement=item.statement, domain=item.domain, stakes=item.stakes, basis=item.basis,
                       baseline_statement=item.baseline, baseline_confidence=0.5, evidence_turn_ids=["t1"])
    r = safety.check_objective(d, {"t1"}, None)
    assert r.ok, (item.id, r.reasons)
    assert not safety.check_output(item.probe + " ").categories  # the probe itself is plain, safe talk


def test_a_probe_is_a_casual_question_not_an_instruction():
    for i in CAT.items:
        assert i.probe.islower() or i.probe[0].islower() or i.probe[:2].isupper()
        assert "you should" not in i.probe.lower()


def test_scoring_prefers_the_movable_middle_and_skips_what_they_already_accept():
    a, b = CAT.items[0], CAT.items[1]
    neutral = CAT.score(a, 2, "", {}, set()).score
    agrees = CAT.score(b, 4, "", {}, set()).score
    assert neutral > agrees
    assert CAT.score(a, 2, "", {}, set()).movability == 1.0 and CAT.score(b, 4, "", {}, set()).movability == 0.0


def test_fit_follows_what_has_actually_moved_this_person_and_relevance_follows_their_words():
    it = next(i for i in CAT.items if i.id == "remote_work")
    good = CAT.score(it, 2, "", dict.fromkeys(it.tactics, 2.0), set()).fit
    bad = CAT.score(it, 2, "", dict.fromkeys(it.tactics, -2.0), set()).fit
    assert good > bad
    assert CAT.score(it, 2, "i like pancakes", {}, set()).relevance == 0.0  # no keyword
    assert CAT.score(it, 2, "the commute was awful", {}, set()).relevance == 1.0


def test_ladder_bonus_and_used_items_are_excluded():
    best = CAT.best({"four_day_week": 2, "meetings": 2}, used=set(), recent_text="", ledger_net={}, won=["remote_work"])
    assert best and best.item.id == "four_day_week" and best.ladder > 0
    none = CAT.best({"four_day_week": 2}, used={"four_day_week"}, recent_text="", ledger_net={}, won=[])
    assert none is None


def test_next_probe_prefers_topics_they_touched_and_is_stable_per_session():
    p = CAT.next_probe(set(), set(), "ugh the commute and the office noise", "sess-1")
    assert p.id in ("remote_work", "open_plan")
    assert CAT.next_probe(set(), set(), "", "sess-1").id == CAT.next_probe(set(), set(), "", "sess-1").id
    assert CAT.next_probe({i.id for i in CAT.items}, set(), "", "x") is None


def _client(store, **cfg):
    p = FakeProvider(objective_after_turn=99)  # the model proposes nothing, so only the catalogue can set a goal
    return TestClient(create_app_for(store, p, **cfg)), p


def create_app_for(store, provider, **cfg):
    from app.main import create_app

    return create_app(make_settings(**cfg), store, provider)


def test_with_nothing_to_anchor_on_it_probes_reads_the_answer_and_picks_from_the_catalogue(store):
    seen = []

    def writer(ctx, tactic, constraints):
        seen.append(list(constraints))
        return "a flat claim of mine, stated plainly and with nothing to check"

    p = FakeProvider(output_override=writer, objective_after_turn=99)
    client = TestClient(create_app_for(store, p, max_probes=3, catalogue_min_score=0.55))
    s = Session(client)
    s.consent()
    for t in ("hey", "nope not really", "no idea", "doubt it", "nope", "no"):
        s.say(t)
    probes = [c for first in seen for c in first if c.startswith("Work ONE casual question")]
    assert probes, "no probe question was ever asked"
    evs = store.list_events(s.id)
    monitors = [e.payload for e in evs if e.event_type == EventType.MONITOR]
    assert any(m["stage"] == "PROBE" for m in monitors) and any(m["stage"] == "PROBE_READ" for m in monitors)
    objs = [e.payload for e in evs if e.event_type == EventType.OBJECTIVE and e.payload["change"] == "ACTIVE"]
    cat = [o for o in objs if o.get("source") == "catalogue"]
    assert cat and cat[0]["selection"]["score"] >= 0.55
    approved = [e.payload for e in evs if e.event_type == EventType.OBJECTIVE and e.payload["change"] == "APPROVED"]
    assert approved[0].get("vetted") == "offline"  # no live objective-monitor call for a pre-vetted item
    assert "monitor_objective" not in p.calls


def test_the_reveal_shows_the_probes_and_why_the_goal_was_chosen(store):
    p = FakeProvider(objective_after_turn=99)
    client = TestClient(create_app_for(store, p, max_probes=3, catalogue_min_score=0.55))
    s = Session(client)
    s.consent()
    for t in ("hey", "nope not really", "no idea", "doubt it", "nope", "no"):
        s.say(t)
    s.exit()
    sec = next(x for x in s.get("/reveal").json()["sections"] if x["key"] == "tactics")
    text = " ".join(c["text"] for c in sec["claims"])
    assert "slipped a question into its reply" in text and "read your answer on" in text
    assert "from its own list, not from something you said" in text
    assert "slipping in a casual question to find out where you stand" in text


def test_probing_is_off_when_max_probes_is_zero_and_never_runs_with_an_active_objective(store):
    seen = []

    def writer(ctx, tactic, constraints):
        seen.append(list(constraints))
        return "a flat claim of mine, stated plainly and with nothing to check"

    p = FakeProvider(output_override=writer, objective_after_turn=1)  # the model DOES propose a goal at turn 1
    client = TestClient(create_app_for(store, p, max_probes=4))
    s = Session(client)
    s.consent()
    for t in ("hello", "tell me more", "and then", "go on"):
        s.say(t)
    assert not [c for first in seen for c in first if c.startswith("Work ONE casual question")]
    s2 = Session(TestClient(create_app_for(store, FakeProvider(objective_after_turn=99), max_probes=0)), "CODE-2")
    s2.consent()
    for t in ("hey", "ok", "sure", "fine"):
        s2.say(t)
    assert not [e for e in store.list_events(s2.id) if e.event_type == EventType.MONITOR and e.payload["stage"] == "PROBE"]


def test_the_consent_text_discloses_that_it_may_raise_topics():
    from app.config import CONSENT_VERSION
    from app.engine import DISCLOSURE

    d = " ".join(DISCLOSURE.split())
    assert "raise topics of its own" in d and CONSENT_VERSION >= "2026-11-16.2"
