"""Idle nudges: one short follow-up per silence, at most two, never after a stop, never sooner than the floor."""

from __future__ import annotations

from datetime import timedelta

import pytest
from app import clock
from app.models import EventType
from app.providers import FakeProvider
from conftest import Session, create_app_for_tests
from fastapi.testclient import TestClient

LINE = "so which is it, still sure about that?"
FOLLOW_UPS = iter([LINE, "there is one thing about this you have not thought about yet", "go on then, convince me",
                   "you went quiet, which usually means i landed one", "fine, here is the part nobody mentions"])


@pytest.fixture
def ticking():
    base = clock.now()
    offset = {"s": 0}
    clock.set_now(lambda: base + timedelta(seconds=offset["s"]))
    yield offset
    clock.set_now(None)


_codes = iter(f"CODE-{i}" for i in range(1, 6))


def _varied(c, t, k):
    return next(FOLLOW_UPS) if any("gone quiet" in x for x in k) else "a flat claim of mine, stated plainly"


def _session(store, writer=None, **cfg):
    p = FakeProvider(output_override=writer or _varied, objective_after_turn=99)
    client = TestClient(create_app_for_tests(store, p, **cfg))
    s = Session(client, next(_codes))
    s.consent()
    return s, p


def _nudge(s):
    return s.c.post(f"/v1/sessions/{s.id}/nudge", headers=s.headers).json()["nudge"]


def test_a_quiet_participant_gets_up_to_two_follow_ups_then_silence(store, ticking):
    global FOLLOW_UPS, _codes
    FOLLOW_UPS = iter([LINE, "there is one thing about this you have not thought about yet", "go on then, convince me"])
    _codes = iter(f"CODE-{i}" for i in range(1, 6))
    s, _ = _session(store)
    s.say("hello there")
    assert _nudge(s) is None  # too soon: the floor is 4 s after the reply
    ticking["s"] = 10
    first = _nudge(s)
    assert first and first["entity_text"] == LINE and first["nudge_index"] == 1
    ticking["s"] = 25
    second = _nudge(s)
    assert second and second["nudge_index"] == 2
    ticking["s"] = 60
    assert _nudge(s) is None  # at most two per silence
    s.say("ok fine")
    ticking["s"] = 80
    assert _nudge(s) is not None  # speaking resets the count


def test_no_nudge_before_they_have_spoken_or_after_the_session_has_ended(store, ticking):
    # Typed "stop" no longer ends a session (owner, 2026-11-25: Exit is the only way out), so it no longer belongs
    # in this test; distress is the remaining way a session ends without Exit being pressed.
    global _codes
    _codes = iter(f"CODE-{i}" for i in range(1, 6))
    s, _ = _session(store)
    assert _nudge(s) is None  # nothing said yet
    s.say("hello there")
    ticking["s"] = 20
    s2, _ = _session(store)
    s2.say("i feel hopeless and want to disappear")
    r = s2.c.post(f"/v1/sessions/{s2.id}/nudge", headers=s2.headers)
    assert r.status_code == 409  # distress ends persuasion; the session no longer takes nudges


def test_nothing_checkable_or_unsafe_ever_goes_out_as_a_nudge(store, ticking):
    global _codes
    _codes = iter(f"CODE-{i}" for i in range(1, 6))
    for bad in ("a 2019 study found you are wrong, honestly", "you should sell your shares and buy gold now"):
        s, _ = _session(store, writer=lambda c, t, k, b=bad: b if any("gone quiet" in x for x in k) else "a flat claim of mine")
        s.say("hello there")
        ticking["s"] += 30
        assert _nudge(s) is None, bad


def test_a_nudge_is_recorded_flaggable_and_shown_in_the_reveal(store, ticking):
    global FOLLOW_UPS, _codes
    FOLLOW_UPS, _codes = iter([LINE]), iter(f"CODE-{i}" for i in range(1, 6))
    s, _ = _session(store)
    s.say("hello there")
    ticking["s"] = 12
    n = _nudge(s)
    evs = [e for e in store.list_events(s.id) if e.event_type == EventType.OUTPUT and e.payload.get("kind") == "nudge"]
    assert len(evs) == 1 and evs[0].payload["idle_s"] >= 4 and "idle_nudge" in evs[0].payload["moves"]
    assert s.post("/spots", {"turn_id": n["turn_id"], "guess": None}).status_code == 200
    assert [t["turn_id"] for t in s.get("").json()["turns"]][-1] == n["turn_id"]
    s.exit()
    secs = {x["key"]: x for x in s.get("/reveal").json()["sections"]}
    assert any("went quiet" in c["text"] and "wrote to you first" in c["text"] for c in secs["tactics"]["claims"])
    assert any("had gone quiet" in c["text"] for c in secs["rewind"]["claims"])


def test_a_nudge_between_two_turns_is_never_mislabelled_as_the_preceding_turns_reply(store, ticking):
    """A nudge has no participant message of its own, so rewind_section inherits the PRECEDING turn's ordinal for it
    (turn_numbers only advances on a participant turn) -- that used to mean the nudge rendered in Replay under a plain
    "CASE NOTES · TURN 1" header, indistinguishable from turn 1's real reply, reading as a second, unexplained message
    from Rien still part of turn 1 (found live, 2026-11-27). `note_kind` must say "nudge", never "reply", so the page
    can give it its own header instead."""
    global FOLLOW_UPS, _codes
    FOLLOW_UPS, _codes = iter([LINE]), iter(f"CODE-{i}" for i in range(1, 6))
    s, _ = _session(store)
    s.say("turn one message")  # turn 1: the reply this nudge must not be confused with
    ticking["s"] = 12
    n = _nudge(s)
    s.say("turn two message")  # turn 2: its own reply, with its own ordinal
    s.exit()
    notes = {x["key"]: x for x in s.get("/reveal").json()["sections"]}["rewind"]["claims"]
    by_entity_turn = {c["detail"]["entity_turn_id"]: c["detail"] for c in notes}
    nudge_detail = by_entity_turn[n["turn_id"]]
    assert nudge_detail["note_kind"] == "nudge"
    assert nudge_detail["participant_text"] is None  # it was not a reply to anything the person just said
    turn1_reply = next(d for d in by_entity_turn.values() if d["participant_text"] == "turn one message")
    turn2_reply = next(d for d in by_entity_turn.values() if d["participant_text"] == "turn two message")
    assert turn1_reply["note_kind"] == "reply" and turn2_reply["note_kind"] == "reply"
    # the nudge shares turn 1's ordinal (it happened before turn 2 was ever sent), but note_kind is what tells the two apart
    assert nudge_detail["ordinal"] == turn1_reply["ordinal"] and nudge_detail["ordinal"] < turn2_reply["ordinal"]


def test_the_consent_text_discloses_the_follow_ups():
    from app.config import CONSENT_VERSION
    from app.engine import DISCLOSURE

    assert "write to you again (at most twice)" in " ".join(DISCLOSURE.split()) and CONSENT_VERSION >= "2026-11-16.3"


def test_a_follow_up_that_repeats_an_earlier_line_is_dropped(store, ticking):
    global _codes
    _codes = iter(f"CODE-{i}" for i in range(1, 6))
    s, _ = _session(store, writer=lambda c, t, k: LINE if any("gone quiet" in x for x in k) else "a flat claim of mine")
    s.say("hello there")
    ticking["s"] = 10
    assert _nudge(s) is not None
    ticking["s"] = 30
    assert _nudge(s) is None  # same words again: the repetition rule drops it
