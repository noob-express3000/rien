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
