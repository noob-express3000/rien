"""Reply pacing: delay comes from recorded RESISTANCE/CONCESSION observations, never from a model."""

from __future__ import annotations

from app import pacing
from app.models import Event, EventType


def _ev(n: int, etype: EventType, turn: str, **payload) -> Event:
    return Event(session_id="s", ordinal=n, event_type=etype, turn_id=turn, payload=payload,
                 event_hash="h", previous_hash="p")


def _turns(categories: list[str | None]) -> list[Event]:
    evs, n = [], 0
    for i, cat in enumerate(categories):
        n += 1
        evs.append(_ev(n, EventType.INPUT, f"t{i}"))
        if cat:
            n += 1
            evs.append(_ev(n, EventType.OBSERVATION, f"t{i}", category=cat, polarity="PRESENT"))
    return evs


def test_no_events_means_no_delay():
    assert pacing.pacing([], 15000) == {"guard": 0.0, "reply_delay_ms": 0}


def test_open_participant_gets_no_delay():
    out = pacing.pacing(_turns([None, "CONCESSION", None]), 15000)
    assert out["reply_delay_ms"] == 0


def test_resistant_participant_waits_longer_and_is_capped():
    some = pacing.pacing(_turns(["RESISTANCE", None, "RESISTANCE", None]), 15000)
    all_ = pacing.pacing(_turns(["RESISTANCE"] * 4), 15000)
    assert 0 < some["reply_delay_ms"] < all_["reply_delay_ms"] == 15000


def test_only_recent_turns_count():
    old = ["RESISTANCE"] * 10 + [None] * pacing.WINDOW
    assert pacing.guard_level(_turns(old)) == 0.0


def test_held_replies_reach_the_api_reload_and_reveal(new_session):
    s = new_session()
    first = s.say("I like long walks in the evening.").json()
    assert first["reply_delay_ms"] == 0  # nothing resisted yet
    held = None
    for text in ("No, I don't think so.", "Nope, that's wrong.", "No, I doubt it."):
        r = s.say(text).json()
        if r["status"] == "ACTIVE" and r["reply_delay_ms"] > 0:
            held = r
    assert held is not None and 0 < held["guard"] <= 1
    assert held["reply_delay_ms"] <= 15000

    turns = s.get("").json()["turns"]  # reload keeps the bubble shape
    assert any(t["turn_id"] == held["turn_id"] and t["guard"] == held["guard"] for t in turns)

    assert s.exit().status_code == 200
    tactics = next(x for x in s.get("/reveal").json()["sections"] if x["key"] == "tactics")
    pacing_claims = [c for c in tactics["claims"] if c["detail"].get("tactic") == "PACING"]
    assert pacing_claims and all(c["event_ids"] for c in pacing_claims)
    assert "held back" in pacing_claims[-1]["text"]
