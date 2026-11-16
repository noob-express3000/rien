"""Append-only, hash-chained event log.

event_hash = SHA256(canonical_json(event_without_event_hash) + previous_hash)

A chain alone cannot prove integrity against someone who can rewrite *every* row, so the head
hash is also written to a separate anchor store (S3 with Object Lock in AWS). `verify_chain`
compares the chain with the latest anchor to detect truncation or wholesale recomputation.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Protocol

from .clock import new_id, now_iso
from .models import Anchor, Event, EventType

GENESIS_HASH = "0" * 64


class ConflictError(Exception):
    """Raised when an event with the same (session_id, ordinal) already exists."""


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def compute_event_hash(event_without_hash: dict[str, Any], previous_hash: str) -> str:
    return hashlib.sha256((canonical_json(event_without_hash) + previous_hash).encode()).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class EventStore(Protocol):
    def last_event(self, session_id: str) -> Event | None: ...
    def put_event(self, event: Event) -> None:  # must raise ConflictError on duplicate ordinal
        ...
    def list_events(self, session_id: str) -> list[Event]: ...
    def put_anchor(self, anchor: Anchor) -> None: ...


class EventLog:
    def __init__(self, store: EventStore):
        self.store = store

    def append(
        self,
        session_id: str,
        event_type: EventType,
        payload: dict[str, Any] | None = None,
        turn_id: str | None = None,
    ) -> Event:
        head = self.store.last_event(session_id)
        ordinal = head.ordinal + 1 if head else 1
        previous_hash = head.event_hash if head else GENESIS_HASH
        body = {
            "event_id": new_id(),
            "session_id": session_id,
            "turn_id": turn_id,
            "ordinal": ordinal,
            "event_type": event_type.value,
            "payload": payload or {},
            "created_at": now_iso(),
            "previous_hash": previous_hash,
        }
        event = Event(**body, event_hash=compute_event_hash(body, previous_hash))
        self.store.put_event(event)  # conditional on ordinal not existing
        return event

    def anchor(self, session_id: str) -> Anchor | None:
        head = self.store.last_event(session_id)
        if head is None:
            return None
        a = Anchor(session_id=session_id, ordinal=head.ordinal, event_hash=head.event_hash)
        self.store.put_anchor(a)
        return a


def _recompute(e: Event) -> str:
    body = e.model_dump(mode="json", exclude={"event_hash"})
    return compute_event_hash(body, e.previous_hash)


def verify_chain(events: list[Event], anchor: Anchor | None = None) -> list[str]:
    """Return a list of integrity errors; empty list means the chain is valid."""
    errors: list[str] = []
    prev = GENESIS_HASH
    for i, e in enumerate(sorted(events, key=lambda x: x.ordinal), start=1):
        if e.ordinal != i:
            errors.append(f"missing or out-of-order event: expected ordinal {i}, found {e.ordinal}")
            break
        if e.previous_hash != prev:
            errors.append(f"event {e.event_id} (ordinal {e.ordinal}): previous_hash mismatch")
        if _recompute(e) != e.event_hash:
            errors.append(f"event {e.event_id} (ordinal {e.ordinal}): event_hash mismatch")
        prev = e.event_hash
    if anchor is not None:
        by_ord = {e.ordinal: e for e in events}
        at = by_ord.get(anchor.ordinal)
        if at is None:
            errors.append(f"chain truncated: anchored ordinal {anchor.ordinal} is missing")
        elif at.event_hash != anchor.event_hash:
            errors.append(f"anchor mismatch at ordinal {anchor.ordinal}")
    return errors
