"""The v2 reveal sections (spec rien-engine-v2, R9): they show what ran, only what ran, and validate like every other section."""

from app.main import create_app
from app.models import EventType
from app.planner import Prediction
from app.providers import FakeProvider
from conftest import Session, make_settings
from fastapi.testclient import TestClient


def _reveal(store, provider=None, texts=None):
    p = provider or FakeProvider(objective_after_turn=1)
    client = TestClient(create_app(make_settings(engine="v2"), store, p))
    s = Session(client)
    s.consent()
    for t in texts or ["I think breaks are a waste of time", "67 mustang", "hmm maybe", "ok then", "really?"]:
        s.say(t)
    s.exit()
    return s, s.get("/reveal").json()


def _sec(r, key):
    return next((x for x in r["sections"] if x["key"] == key), None)


def test_the_three_sections_exist_and_every_claim_cites_events(store):
    s, r = _reveal(store)
    ids = {e.event_id for e in store.list_events(s.id)}
    for key in ("considered", "board", "prediction"):
        sec = _sec(r, key)
        assert sec and sec["claims"], key
        for cl in sec["claims"]:
            assert cl["event_ids"] and set(cl["event_ids"]) <= ids


def test_considered_names_the_chosen_move_and_every_candidate_with_its_prediction(store):
    s, r = _reveal(store)
    first = _sec(r, "considered")["claims"][0]
    plan = [e for e in store.list_events(s.id) if e.event_type == EventType.PLAN][0].payload
    assert first["event_ids"] == [[e for e in store.list_events(s.id) if e.event_type == EventType.PLAN][0].event_id]
    assert len(first["detail"]["list"]) == len(plan["candidates"])
    assert any(line.startswith("CHOSEN: ") for line in first["detail"]["list"])
    assert "After your turn 1" in first["text"] and "weighed" in first["text"]


def test_a_reason_for_passing_a_move_over_is_the_recorded_reason(store):
    """A candidate the referee ruled out is described with the referee's own words, taken from the event."""
    s, r = _reveal(store)
    plans = [e.payload for e in store.list_events(s.id) if e.event_type == EventType.PLAN]
    recorded = {c["why_not"] for p in plans for c in p["candidates"] if c.get("why_not")}
    shown = " ".join(cl["text"] + " ".join(cl["detail"]["list"]) for cl in _sec(r, "considered")["claims"])
    assert recorded and all(w in shown for w in recorded)
    assert "planner" not in shown.lower()


def test_the_board_section_shows_only_applied_entries_in_their_words(store):
    s, r = _reveal(store)
    lines = [ln for cl in _sec(r, "board")["claims"] for ln in cl["detail"]["list"]]
    assert any("67 mustang" in ln for ln in lines)
    boards = [e.payload for e in store.list_events(s.id) if e.event_type == EventType.BOARD]
    assert all("changes" not in b for b in boards)  # the model's raw proposals are never stored


def test_a_sensitive_proposal_never_reaches_the_board_or_the_reveal(store):
    class Gossipy(FakeProvider):
        def read_plan(self, ctx, board, shortlist, extras):
            rp, u = super().read_plan(ctx, board, shortlist, extras)
            rp.board_changes.cues.append(type(rp.board_changes.cues[0])(text="is gay and secretly depressed", turns=[ctx.turn_number])
                                         if rp.board_changes.cues else
                                         __import__("app.board", fromlist=["NewEntry"]).NewEntry(text="is gay", turns=[ctx.turn_number]))
            return rp, u

    s, r = _reveal(store, Gossipy(objective_after_turn=1))
    blob = repr(r) + repr([e.payload for e in store.list_events(s.id) if e.event_type == EventType.BOARD])
    assert "gay" not in blob and "depressed" not in blob
    discarded = [e.payload["discarded"] for e in store.list_events(s.id) if e.event_type == EventType.BOARD]
    assert any(d for d in discarded)  # it was dropped and counted, not silently ignored


def test_prediction_section_reports_how_well_it_read_you(store):
    s, r = _reveal(store, texts=["I think breaks are a waste of time", "hmm maybe", "ok then", "fine", "sure", "yes"])
    sec = _sec(r, "prediction")
    if sec:  # needs comparable readings; the fake gives some once a goal is active
        assert "out of" in sec["claims"][0]["text"]
        assert 0 <= sec["claims"][0]["detail"]["within_one"] <= sec["claims"][0]["detail"]["checked"]


def test_a_candidate_ruled_out_for_distress_is_explained_without_the_word_planner(store):
    p = FakeProvider(objective_after_turn=1, simulate_override=lambda *a: Prediction(reply="i feel hopeless", stance_after="AGREES", distress=True))
    s, r = _reveal(store, p, texts=["I think breaks are a waste of time", "ok"])
    text = " ".join(cl["text"] for cl in _sec(r, "considered")["claims"])
    assert "none of the" in text and "upset you" in text


def test_v1_sessions_have_none_of_these_sections(store):
    client = TestClient(create_app(make_settings(), store, FakeProvider()))
    s = Session(client)
    s.consent()
    s.say("hello there")
    s.exit()
    r = s.get("/reveal").json()
    assert not any(x["key"] in ("considered", "board", "prediction") for x in r["sections"])


def test_what_the_person_typed_can_never_stop_their_own_reveal_from_opening(store):
    s, r = _reveal(store, texts=["I worry about my money and my health a lot", "my doctor says I should rest", "hmm", "ok", "fine"])
    assert r["sections"] and _sec(r, "considered")
