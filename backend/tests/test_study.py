"""The study-only session (2026-11-18, replacing the arcade's): it needs no agreement, so it must never reach the chat."""

from __future__ import annotations

from app.models import EventType


def _study(client):
    r = client.post("/v1/study", json={"code": "TEST-PASS"})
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


def test_exit_reads_the_record_once_and_its_reveal_is_the_same_as_a_fresh_one(new_session, store, monkeypatch):
    """Owner, 2026-11-18: "Exit lags for longer conversations". Exit used to read the whole log twice and read back the
    anchor it had just written. Now one read, and nothing is lost by it."""
    s = new_session()
    for i in range(6):
        s.say(f"I think breaks are fine, mostly ({i})")
    reads = {"events": 0, "anchor": 0}
    real_list, real_anchor = store.list_events, store.get_anchor
    monkeypatch.setattr(store, "list_events", lambda sid: reads.__setitem__("events", reads["events"] + 1) or real_list(sid))
    monkeypatch.setattr(store, "get_anchor", lambda sid: reads.__setitem__("anchor", reads["anchor"] + 1) or real_anchor(sid))
    r = s.exit()
    assert r.status_code == 200
    assert reads == {"events": 1, "anchor": 0}
    assert r.json()["debrief"] == s.get("/reveal").json()
