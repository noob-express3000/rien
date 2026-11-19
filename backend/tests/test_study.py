"""The study-only session (2026-11-18, replacing the arcade's): it needs no agreement, so it must never reach the chat."""

from __future__ import annotations

from app.models import EventType


def _study(client):
    r = client.post("/v1/study")
    assert r.status_code == 200
    j = r.json()
    return j["session_id"], {"Authorization": f"Bearer {j['token']}"}


def test_a_study_session_runs_the_quiz_without_an_agreement(client):
    sid, h = _study(client)
    r = client.post(f"/v1/sessions/{sid}/quiz/round", headers=h)
    assert r.status_code == 200 and r.json()["options"]
    a = client.post(f"/v1/sessions/{sid}/quiz/answer", headers=h, json={"round_id": r.json()["round_id"], "guess": r.json()["options"][0]})
    assert a.status_code == 200 and "correct" in a.json()


def test_a_study_session_can_never_chat_be_profiled_or_get_a_reveal(client, engine):
    sid, h = _study(client)
    assert client.post(f"/v1/sessions/{sid}/messages", headers=h, json={"text": "hello"}).status_code == 409
    assert client.post(f"/v1/sessions/{sid}/nudge", headers=h).status_code in (404, 409, 422)
    assert client.get(f"/v1/sessions/{sid}/reveal", headers=h).status_code == 409
    events = engine.store.list_events(sid)
    assert not any(e.event_type in (EventType.INPUT, EventType.OUTPUT, EventType.OBSERVATION) for e in events)


def test_the_arcade_is_gone(client):
    assert client.post("/v1/arcade").status_code in (404, 405)
    sid, h = _study(client)
    assert client.get(f"/v1/sessions/{sid}/games/rps/params", headers=h).status_code == 404
