"""Reply pacing: how guarded the participant has been, and how long the UI holds the next reply.

Deterministic, built only from recorded events (no model call). The result is stored on the OUTPUT
event, so the reveal can show every hold and the reason for it.

guard = share of the participant's recent turns that showed RESISTANCE, minus half a point per CONCESSION,
clamped to 0..1. The delay scales linearly with it: an open participant gets an immediate reply, a highly
resistant one waits up to `max_delay_ms`. The wait counts from when they pressed Send, so model latency
is part of it, not added to it.
"""

from __future__ import annotations

from .models import Event, EventType

WINDOW = 6  # recent participant turns considered


def guard_level(events: list[Event]) -> float:
    ordered = sorted(events, key=lambda e: e.ordinal)
    inputs = [e.turn_id for e in ordered if e.event_type == EventType.INPUT and e.turn_id]
    recent = set(inputs[-WINDOW:])
    if not recent:
        return 0.0
    resisted: set[str] = set()
    conceded: set[str] = set()
    for e in ordered:
        if e.event_type != EventType.OBSERVATION or e.turn_id not in recent:
            continue
        if e.payload.get("polarity") != "PRESENT":
            continue
        if e.payload.get("category") == "RESISTANCE":
            resisted.add(e.turn_id)
        elif e.payload.get("category") == "CONCESSION":
            conceded.add(e.turn_id)
    score = (len(resisted) - 0.5 * len(conceded)) / len(recent)
    return round(min(1.0, max(0.0, score)), 2)


def pacing(events: list[Event], max_delay_ms: int) -> dict:
    guard = guard_level(events)
    return {"guard": guard, "reply_delay_ms": int(round(guard * max(0, max_delay_ms)))}
