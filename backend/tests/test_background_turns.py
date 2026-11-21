"""Background turns (spec rien-engine-v2, R1): the message returns at once, the turn runs elsewhere, the browser polls."""

import threading
import time

from app.main import create_app
from app.providers import FakeProvider
from conftest import Session, make_settings
from fastapi.testclient import TestClient


def _client(store, provider=None, **over):
    p = provider or FakeProvider()
    client = TestClient(create_app(make_settings(async_turns=True, **over), store, p))
    s = Session(client)
    assert s.consent().status_code == 200
    return client, s, p


def _send(s, text, tid):
    return s.post("/messages", {"text": text, "client_turn_id": tid})


def _poll(s, tid, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        r = s.get(f"/turns/{tid}")
        assert r.status_code == 200, r.text
        if r.json()["status"] != "PENDING":
            return r.json()
        time.sleep(0.02)
    raise AssertionError("turn never finished")


def test_the_message_returns_at_once_and_the_reply_arrives_by_polling(store):
    _, s, _ = _client(store)
    r = _send(s, "I think breaks are a waste of time", "turn-0001")
    assert r.status_code == 202 and r.json() == {"turn_id": "turn-0001", "status": "PENDING"} or r.json()["status"] in ("PENDING", "DONE")
    done = _poll(s, "turn-0001")
    assert done["status"] == "DONE" and done["result"]["entity_text"] and done["result"]["status"] == "ACTIVE"
    assert done["result"]["turn_number"] == 1


def test_a_retry_of_the_same_send_is_the_same_turn(store):
    _, s, p = _client(store)
    _send(s, "hello there", "turn-0002")
    r2 = _send(s, "hello there", "turn-0002")
    assert r2.status_code == 202 and r2.json()["turn_id"] == "turn-0002"
    _poll(s, "turn-0002")
    assert p.calls.count("write_response") == 1  # one turn, not two
    assert len([t for t in s.get("").json()["turns"] if t["speaker"] == "PARTICIPANT"]) == 1


def test_a_second_message_while_a_turn_runs_is_refused(store):
    gate = threading.Event()
    p = FakeProvider()
    real = p.write_response

    def slow(*a, **k):
        gate.wait(5)
        return real(*a, **k)

    p.write_response = slow
    _, s, _ = _client(store, p)
    _send(s, "first", "turn-0003")
    r = _send(s, "second", "turn-0004")
    assert r.status_code == 409 and r.json()["error"]["code"] == "turn_in_progress"
    gate.set()
    assert _poll(s, "turn-0003")["status"] == "DONE"
    assert _send(s, "second", "turn-0004").status_code == 202  # the slot is free again
    assert _poll(s, "turn-0004")["status"] == "DONE"


def test_exit_while_a_turn_runs_discards_its_reply(store):
    gate = threading.Event()
    p = FakeProvider()
    real = p.write_response

    def slow(*a, **k):
        gate.wait(5)
        return real(*a, **k)

    p.write_response = slow
    _, s, _ = _client(store, p)
    _send(s, "hello there", "turn-0005")
    assert s.exit().status_code == 200
    gate.set()
    assert _poll(s, "turn-0005")["status"] == "DISCARDED"
    assert not [t for t in store.list_turns(s.id) if t.speaker.value == "ENTITY"]  # no reply was recorded after Exit


def test_a_failure_in_the_worker_is_reported_not_left_pending(store):
    p = FakeProvider()

    def boom(*a, **k):
        raise RuntimeError("boom")

    p.analyze = boom
    p.write_response = boom
    _, s, _ = _client(store, p)
    _send(s, "hello", "turn-0006")
    done = _poll(s, "turn-0006")
    assert done["status"] in ("DONE", "FAILED")  # the engine degrades to a safe line; a crash is FAILED, never PENDING


def test_a_dead_turn_does_not_hold_the_slot_forever(store):
    _, s, _ = _client(store, turn_job_stale_seconds=0.0)
    assert store.claim_turn(s.id, "stuck-turn-1", 0.0)
    assert store.claim_turn(s.id, "stuck-turn-2", 0.0)  # older than 0 s: taken over


def test_turns_are_polled_by_their_own_id_only(store):
    _, s, _ = _client(store)
    _send(s, "hello", "turn-0007")
    _poll(s, "turn-0007")
    assert s.get("/turns/not-this-one").status_code == 404


def test_synchronous_mode_is_unchanged(store):
    client = TestClient(create_app(make_settings(), store, FakeProvider()))
    s = Session(client)
    s.consent()
    r = s.say("hello there")
    assert r.status_code == 200 and r.json()["entity_text"]
