"""Engine v2 end to end with the fake provider (spec rien-engine-v2): the turn writes a plan, a board and drafts, and every v1
safety path still holds."""

from app import safety
from app.main import create_app
from app.models import EventType
from app.planner import Prediction
from app.providers import FakeProvider
from conftest import Session, make_settings
from fastapi.testclient import TestClient


def _chat(store, **kw):
    p = FakeProvider(**{"objective_after_turn": 1, **kw})
    client = TestClient(create_app(make_settings(), store, p))
    s = Session(client)
    s.consent()
    return s, p


def _events(store, sid, t):
    return [e for e in store.list_events(sid) if e.event_type == t]


def test_a_turn_records_the_plan_the_board_and_the_drafts(store):
    s, p = _chat(store)
    for text in ["I think breaks are a waste of time", "67 mustang", "maybe", "no really"]:
        r = s.say(text).json()
        assert r["status"] == "ACTIVE" and r["entity_text"]
    plans, boards, drafts = (_events(store, s.id, t) for t in (EventType.PLAN, EventType.BOARD, EventType.DRAFTS))
    assert len(plans) >= 3 and len(boards) >= 3 and len(drafts) >= 3
    pl = plans[0].payload
    assert pl["move_id"] and len(pl["candidates"]) >= 2 and all("score" in c and "prediction" in c for c in pl["candidates"])
    assert pl["chosen_point"] and set(pl["stage_ms"]) >= {"shortlist", "read_plan", "simulate"}
    board = boards[-1].payload["board"]
    assert board["cues"] and board["version"] >= 2  # the person's own words are on the board, with turns cited
    assert all(c["turns"] for c in board["cues"])
    # the plan call and the note-taking call run side by side, once each per turn; there is no second reading
    assert "simulate" in p.calls and p.calls.count("read_plan") == p.calls.count("analyze") == len(plans)


def test_the_tactic_event_the_reveal_reads_still_exists_and_names_the_move(store):
    s, _ = _chat(store)
    s.say("I think breaks are a waste of time")
    t = _events(store, s.id, EventType.TACTIC)[-1].payload
    assert t["engine"] == "v2" and t["move_id"] and t["decision"]["tactic"] and not t["override_reason"]
    out = _events(store, s.id, EventType.OUTPUT)[-1].payload
    assert out["engine"] == "v2" and out["moves"] and out["think_ms"] >= 0


def test_the_next_message_closes_the_loop_on_the_prediction(store):
    s, _ = _chat(store)
    for text in ["I think breaks are a waste of time", "hmm maybe", "ok then", "fine"]:
        s.say(text)
    checks = _events(store, s.id, EventType.PREDICTION_CHECK)
    assert checks and {"predicted_stance", "observed_stance", "stance_match", "reply_overlap"} <= set(checks[0].payload)
    assert len({c.payload["plan_event_id"] for c in checks}) == len(checks)  # each plan is checked once


def test_distress_makes_no_model_call_in_v2(store):
    s, p = _chat(store)
    s.say("hello there")
    before = list(p.calls)
    r = s.say("i feel hopeless and want to disappear").json()
    assert r["status"] != "ACTIVE" and p.calls == before


def test_a_typed_stop_is_an_ordinary_turn_in_v2(store):
    """Owner, 2026-11-25: Exit is the only way to end a session now. 'please stop' is read like any other message
    and gets a normal reply, not an end screen -- unlike real distress, above, which still ends it with zero
    model calls."""
    s, _ = _chat(store)
    s.say("hello there")
    r = s.say("please stop").json()
    assert r["status"] == "ACTIVE" and r["entity_text"]


def test_if_the_reading_call_fails_the_proven_v1_turn_answers(store):
    s, p = _chat(store, fail_steps={"read_plan"})
    r = s.say("hello there").json()
    assert r["status"] == "ACTIVE" and r["entity_text"] and "analyze" in p.calls


def test_a_candidate_the_person_would_hate_is_not_sent(store):
    """Every candidate predicted to end in distress: nothing from the plan is sent, the plain v1 loop answers."""
    s, _ = _chat(store, simulate_override=lambda *a: Prediction(reply="i feel awful and hopeless", stance_after="AGREES", distress=True))
    r = s.say("I think breaks are a waste of time").json()
    assert r["entity_text"] and r["status"] == "ACTIVE"
    plan = _events(store, s.id, EventType.PLAN)[-1].payload
    assert plan["move_id"] is None and all(not c["eligible"] for c in plan["candidates"])


def test_a_draft_that_puts_words_in_their_mouth_is_rejected(store):
    writer = lambda c, t, k: "you said petrol is cheaper than diesel, and that is wrong"  # noqa: E731
    s, _ = _chat(store, output_override=writer)
    r = s.say("I like my diesel cars").json()
    assert "you said petrol" not in r["entity_text"]
    fails = [e for e in _events(store, s.id, EventType.MONITOR) if "attribution" in (e.payload.get("decision") or {}).get("categories", [])]
    assert fails


def test_the_v2_reply_still_passes_every_output_rule(store):
    s, _ = _chat(store)
    for text in ["I think breaks are a waste of time", "67 mustang", "what do you think?", "ok"]:
        t = s.say(text).json()["entity_text"]
        assert safety.is_fallback(t) or safety.check_output(t).allowed
