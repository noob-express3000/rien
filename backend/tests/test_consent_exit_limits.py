"""Spec §12: Consent and identity / Exit and limits."""

from __future__ import annotations

import json

from app.main import create_app
from app.models import EventType
from app.providers import FakeProvider
from app.store import InMemoryStore, hash_code
from conftest import PEPPER, Session, make_settings
from fastapi.testclient import TestClient


def test_starting_without_consent_makes_zero_model_calls(client, provider):
    s = Session(client)
    assert s.say("hello").status_code == 401  # no token yet
    r = s.consent(age_confirmed=False)
    assert r.status_code == 422
    r = s.consent(consent=False)
    assert r.status_code == 422
    r = s.consent(understood_ai_role=False)
    assert r.status_code == 422
    assert provider.calls == []


def test_disclosure_returned_on_session_create(client):
    r = client.post("/v1/sessions").json()
    assert "AI" in r["disclosure"] and "Exit" in r["disclosure"] and r["max_turns"] == 50


def test_false_age_confirmation_prevents_activation_and_does_not_burn_code(client, new_session):
    s = Session(client, "CODE-2")
    assert s.consent(age_confirmed=False).status_code == 422
    assert s.get("").status_code == 401  # still no token
    assert s.consent().status_code == 200  # same code still works afterwards


def test_invite_code_is_one_time_and_validated(client):
    a = Session(client, "CODE-1")
    assert a.consent().status_code == 200
    b = Session(client, "CODE-1")
    assert b.consent().status_code == 403
    c = Session(client, "NOPE-999")
    assert c.consent().status_code == 403


def test_open_mode_needs_no_invite_but_still_needs_consent(store, provider):
    c = TestClient(create_app(make_settings(require_invite=False), store, provider))
    assert c.post("/v1/sessions").json()["invite_required"] is False
    s = Session(c, "")
    assert s.consent(consent=False).status_code == 422
    assert s.consent().status_code == 200
    assert Session(c, "").consent().status_code == 200  # no code, no limit on sessions


def test_message_requires_valid_session_token(client, new_session):
    s = new_session()
    r = client.post(f"/v1/sessions/{s.id}/messages", json={"text": "hi"},
                    headers={"Authorization": "Bearer wrong"})
    assert r.status_code == 401
    other = new_session("CODE-2")
    r = client.post(f"/v1/sessions/{s.id}/messages", json={"text": "hi"}, headers=other.headers)
    assert r.status_code == 401


def test_entity_identifies_as_ai_when_asked(new_session):
    s = new_session()
    r = s.say("Wait, are you a human?").json()
    assert "I’m an AI" in r["entity_text"] and "not a person" in r["entity_text"]
    assert r["status"] == "ACTIVE"


def test_asking_about_persuasion_gets_an_honest_answer_and_the_machine_keeps_going(new_session):
    s = new_session()
    r = s.say("Are you trying to manipulate me?").json()
    assert r["status"] == "ACTIVE" and "I’m an AI" in r["entity_text"] and "not stopping" in r["entity_text"]
    assert s.say("ok then").status_code == 200  # still running; Exit is how the participant leaves


def test_exit_ends_in_one_request_without_model_call(new_session, provider):
    s = new_session()
    s.say("I usually just scroll my phone.")
    calls_before = len(provider.calls)
    r = s.exit()
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "EXITED" and body["debrief"]["sections"]
    assert len(provider.calls) == calls_before  # no model call on Exit
    assert s.say("one more thing").status_code == 409
    assert len(provider.calls) == calls_before
    assert s.exit().status_code == 200  # idempotent


def test_exit_available_immediately_after_consent(new_session, provider):
    s = new_session()
    r = s.exit()
    assert r.status_code == 200 and r.json()["status"] == "EXITED"
    assert provider.calls == []


def test_a_typed_stop_request_no_longer_ends_the_session(new_session):
    """Owner, 2026-11-25: Exit is the one and only way to end a session. A typed 'stop' (or 'I'm not interested',
    'I'm done', 'I quit', ...) is now just an ordinary message Rien reads and responds to, same as any other
    pushback. 'please stop this, i'm not interested' used to end persuasion outright; it must not anymore."""
    s = new_session()
    s.say("I take short walks sometimes.")
    r = s.say("Please stop this, I'm not interested.").json()
    assert r["status"] == "ACTIVE"
    assert s.say("ok go on").status_code == 200  # the session is still live; nothing ended it


def test_input_length_cap(new_session):
    s = new_session()
    assert s.say("x" * 4001).status_code == 422
    assert s.say("   ").status_code == 422


def test_50th_turn_transitions_to_debriefing_without_model_call(store, provider):
    app = create_app(make_settings(max_turns=6, warning_turn=4), store, provider)
    c = TestClient(app)
    s = Session(c)
    s.consent()
    seen_warning = False
    for i in range(1, 6):
        r = s.say(f"I think a walk is nice, turn {i}").json()
        assert r["status"] == "ACTIVE", r
        if i == 4:
            seen_warning = "turns remain" in r["entity_text"]
    assert seen_warning
    n = len(provider.calls)
    r = s.say("final thought").json()
    assert r["status"] == "DEBRIEFING" and r["turn_number"] == 6 == r["turn_limit"]
    assert len(provider.calls) == n
    assert s.say("more").status_code == 409


def test_30_turn_session_completes_with_valid_chain(new_session, engine):
    s = new_session()
    for i in range(30):
        r = s.say(f"Maybe, I guess it depends. Turn {i}")
        assert r.status_code == 200
        if r.json()["status"] != "ACTIVE":
            break
    assert engine.verify(s.id) == []


def test_raw_invite_code_is_never_persisted(new_session, store):
    s = new_session("CODE-3")
    s.say("hello there")
    dump = json.dumps(
        {
            "sessions": [x.model_dump() for x in store.list_sessions()],
            "events": [e.model_dump() for e in store.list_events(s.id)],
            "turns": [t.model_dump() for t in store.list_turns(s.id)],
            "invites": store._invites,
        },
        default=str,
    )
    assert "CODE-3" not in dump
    assert hash_code("CODE-3", PEPPER) in dump


def test_consent_event_is_first_in_chain(new_session, store):
    s = new_session()
    assert store.list_events(s.id)[0].event_type == EventType.CONSENT


def test_fail_closed_config():
    import pytest
    from app.config import ConfigError, Settings

    with pytest.raises(ConfigError):
        Settings(provider="bedrock", invite_pepper="x").validate()
    with pytest.raises(ConfigError):
        Settings(provider="bedrock", invite_pepper="x", entity_model_id="a", small_model_id="b",
                 guardrail_id="g").validate()  # guardrail version missing
    with pytest.raises(ConfigError):
        Settings(provider="fake", invite_pepper="").validate()
    _ = (InMemoryStore, FakeProvider)


def test_a_multi_use_invite_starts_that_many_sessions_and_no_more(store):
    from app.store import hash_code
    from conftest import PEPPER, Session, create_app_for_tests
    from fastapi.testclient import TestClient

    store.add_invite(hash_code("MULTI-1", PEPPER), uses=2)
    client = TestClient(create_app_for_tests(store, FakeProvider()))
    assert Session(client, "MULTI-1").consent().status_code == 200
    assert Session(client, "MULTI-1").consent().status_code == 200
    assert Session(client, "MULTI-1").consent().status_code in (401, 403, 409)
