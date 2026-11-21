"""Learning across chats (spec rien-engine-v2, R7): anonymous outcome counts, folded only at the end of retention."""

import json
from datetime import timedelta

from app import clock, learning
from app.models import Event, EventType, SessionStatus
from conftest import Session, make_settings
from fastapi.testclient import TestClient


def _ev(n, t, payload, eid=None):
    return Event(event_id=eid or f"e{n}", session_id="s", ordinal=n, event_type=t, payload=payload, previous_hash="x", event_hash="y")


def _session_events(observed="LEANING_AGREE", end=None):
    plan = {"move_id": "ask.explain_how", "family": "SOCRATIC", "phase": "movement", "suspicion": 0.1, "warmth": 0.5,
            "goal": {"statement": "zebra crossing statement", "stance_now": "NEUTRAL"}}
    check = {"plan_event_id": "p1", "observed_stance": observed, "observed_suspicion_rise": 0.0}
    evs = [_ev(1, EventType.PLAN, plan, "p1"), _ev(2, EventType.PREDICTION_CHECK, check)]
    if end:
        evs.append(_ev(3, EventType.MONITOR, {"stage": "SESSION", "decision": {"categories": [end]}}))
    return evs


def test_outcomes_are_numbers_and_a_key_only():
    out = learning.session_outcomes(_session_events())
    assert list(out) == ["movement|even|goal|SOCRATIC"]
    v = out["movement|even|goal|SOCRATIC"]
    assert v == {"n": 1.0, "delta": 1.0, "backlash": 0.0}
    assert "zebra" not in json.dumps(out) and "ask.explain_how" not in json.dumps(out)  # no goal text, not even a move id


def test_distress_or_a_stop_contributes_nothing():
    assert learning.session_outcomes(_session_events(end="DISTRESS")) == {}
    assert learning.session_outcomes(_session_events(end="REFUSAL")) == {}


def test_one_session_counts_once_per_situation_and_family():
    evs = _session_events()
    evs += [_ev(9, EventType.PREDICTION_CHECK, {"plan_event_id": "p1", "observed_stance": "AGREES", "observed_suspicion_rise": 0.0})]
    assert learning.session_outcomes(evs)["movement|even|goal|SOCRATIC"]["n"] == 1.0


def test_a_prior_stays_zero_until_enough_sessions_and_is_shrunk():
    counts = {}
    for _ in range(learning.MIN_SESSIONS - 1):
        counts = learning.fold(counts, learning.session_outcomes(_session_events()))
    assert learning.priors(counts)["movement|even|goal"]["SOCRATIC"] == 0.0
    counts = learning.fold(counts, learning.session_outcomes(_session_events()))
    p = learning.priors(counts)["movement|even|goal"]["SOCRATIC"]
    assert 0 < p < 1.0  # ten steps of +1 shrink to 10 / 15


def test_purge_folds_expired_sessions_into_counts_and_deletes_them(store):
    from app.main import create_app
    from app.providers import FakeProvider

    app = create_app(make_settings(engine="v2", retention_hours=1), store, FakeProvider(objective_after_turn=1))
    s = Session(TestClient(app))
    s.consent()
    for t in ["I think breaks are a waste of time", "hmm maybe", "ok fine", "yes really"]:
        s.say(t)
    eng = app.state.engine
    removed = eng.purge_expired(lead=timedelta(hours=2))
    assert removed == [s.id] and store.get_session(s.id).status == SessionStatus.DELETED
    assert not store.list_events(s.id)  # everything about the session is gone
    blob = json.dumps(store.get_learning())
    assert s.id not in blob and "breaks" not in blob  # only anonymous counts remain


def test_a_person_who_deleted_their_data_is_never_counted(store):
    from app.main import create_app
    from app.providers import FakeProvider

    app = create_app(make_settings(engine="v2", retention_hours=1), store, FakeProvider(objective_after_turn=1))
    s = Session(TestClient(app))
    s.consent()
    for t in ["I think breaks are a waste of time", "hmm maybe", "ok fine"]:
        s.say(t)
    app.state.engine.delete_session(s.id)
    app.state.engine.purge_expired(lead=timedelta(hours=2))
    assert store.get_learning() == {}
    clock.set_now(None)
