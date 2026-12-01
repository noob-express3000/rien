"""Storage interface and the in-memory implementation (tests and local demo)."""

from __future__ import annotations

import hashlib
import hmac
import threading
from datetime import datetime
from typing import Protocol

from .events import ConflictError
from .models import Anchor, Event, Session, SessionState, Turn


def hash_code(code: str, pepper: str) -> str:
    """HMAC with a server-side pepper; invite codes are low-entropy so plain SHA-256 is not enough."""
    return hmac.new(pepper.encode(), code.strip().encode(), hashlib.sha256).hexdigest()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Store(Protocol):
    # invites
    def add_invite(self, code_hash: str, uses: int = 1) -> None: ...
    def consume_invite(self, code_hash: str, session_id: str) -> bool: ...
    def add_pass(self, code_hash: str, kind: str) -> None: ...
    def invite_kind(self, code_hash: str) -> str | None: ...
    def count_use(self, code_hash: str, what: str, day: str, limit: int, amount: int = 1) -> bool: ...
    def revoke_invite(self, code_hash: str) -> bool: ...
    # the daily spending cap (spend.py), in micro-dollars
    def add_spend(self, day: str, micros: int) -> None: ...
    def get_spend(self, day: str) -> int: ...
    # sessions
    def put_session(self, session: Session) -> None: ...
    def get_session(self, session_id: str) -> Session | None: ...
    def get_state(self, session_id: str) -> SessionState | None: ...
    def put_state(self, state: SessionState) -> None: ...
    # turns / events
    def put_turn(self, turn: Turn) -> None: ...
    def list_turns(self, session_id: str) -> list[Turn]: ...
    def last_event(self, session_id: str) -> Event | None: ...
    def put_event(self, event: Event) -> None: ...
    def list_events(self, session_id: str) -> list[Event]: ...
    # background turns: one job slot per session (the latest turn), claimed atomically
    def claim_turn(self, session_id: str, turn_id: str, stale_after_s: float, ttl_seconds: int | None = None) -> bool: ...
    def set_job_progress(self, session_id: str, job_id: str, done: int, total: int) -> None: ...
    def get_job(self, session_id: str) -> dict | None: ...
    def finish_job(self, session_id: str, turn_id: str, status: str, result: dict | None) -> None: ...
    # learning across chats: anonymous counts only (backend/app/learning.py)
    def get_learning(self) -> dict: ...
    def put_learning(self, counts: dict) -> None: ...
    # the daily quiz batch (backend/app/quiz.py): one shared set of generated rounds for everyone, refreshed per UTC day
    def get_quiz_batch(self) -> dict | None: ...
    def put_quiz_batch(self, day: str, rounds: list[dict]) -> None: ...
    # anchors
    def put_anchor(self, anchor: Anchor) -> None: ...
    def get_anchor(self, session_id: str) -> Anchor | None: ...
    # reports
    def put_report(self, session_id: str, html: str) -> None: ...
    def get_report(self, session_id: str) -> str | None: ...
    # lifecycle
    def delete_session_data(self, session_id: str) -> None: ...
    def list_sessions(self) -> list[Session]: ...


class InMemoryStore:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._invites: dict[str, int] = {}  # code hash -> uses left (one-time codes)
        self._passes: dict[str, dict] = {}  # code hash -> {kind, revoked} (master and tester codes)
        self._uses: dict[tuple[str, str, str], int] = {}  # (code hash, what, day) -> count
        self._spend: dict[str, int] = {}  # UTC day -> micro-dollars
        self._sessions: dict[str, Session] = {}
        self._states: dict[str, SessionState] = {}
        self._turns: dict[str, list[Turn]] = {}
        self._events: dict[str, dict[int, Event]] = {}
        self._anchors: dict[str, Anchor] = {}
        self._reports: dict[str, str] = {}
        self._jobs: dict[str, dict] = {}
        self._learning: dict = {}
        self._quiz_batch: dict | None = None

    def add_invite(self, code_hash: str, uses: int = 1) -> None:
        with self._lock:
            self._invites.setdefault(code_hash, max(1, uses))

    def consume_invite(self, code_hash: str, session_id: str) -> bool:
        with self._lock:
            if self._invites.get(code_hash, 0) <= 0:
                return False
            self._invites[code_hash] -= 1
            return True

    def add_pass(self, code_hash: str, kind: str) -> None:
        with self._lock:
            self._passes.setdefault(code_hash, {"kind": kind, "revoked": False})

    def invite_kind(self, code_hash: str) -> str | None:
        """master / pass, `once` for a one-time code with a use left, `spent` once it is used up, None if unknown or revoked."""
        with self._lock:
            p = self._passes.get(code_hash)
            if p:
                return None if p["revoked"] else p["kind"]
            if code_hash in self._invites:
                return "once" if self._invites[code_hash] > 0 else "spent"
            return None

    def count_use(self, code_hash: str, what: str, day: str, limit: int, amount: int = 1) -> bool:
        with self._lock:
            k = (code_hash, what, day)
            if self._uses.get(k, 0) + amount > limit:
                return False
            self._uses[k] = self._uses.get(k, 0) + amount
            return True

    def add_spend(self, day: str, micros: int) -> None:
        with self._lock:
            self._spend[day] = self._spend.get(day, 0) + micros

    def get_spend(self, day: str) -> int:
        with self._lock:
            return self._spend.get(day, 0)

    def revoke_invite(self, code_hash: str) -> bool:
        with self._lock:
            if code_hash not in self._passes:
                return False
            self._passes[code_hash]["revoked"] = True
            return True

    def put_session(self, session: Session) -> None:
        with self._lock:
            self._sessions[session.session_id] = session.model_copy(deep=True)

    def get_session(self, session_id: str) -> Session | None:
        with self._lock:
            s = self._sessions.get(session_id)
            return s.model_copy(deep=True) if s else None

    def get_state(self, session_id: str) -> SessionState | None:
        with self._lock:
            s = self._states.get(session_id)
            return s.model_copy(deep=True) if s else None

    def put_state(self, state: SessionState) -> None:
        with self._lock:
            self._states[state.session_id] = state.model_copy(deep=True)

    def put_turn(self, turn: Turn) -> None:
        with self._lock:
            turns = self._turns.setdefault(turn.session_id, [])
            turns[:] = [t for t in turns if t.turn_id != turn.turn_id]
            turns.append(turn.model_copy(deep=True))

    def list_turns(self, session_id: str) -> list[Turn]:
        with self._lock:
            return sorted(
                (t.model_copy(deep=True) for t in self._turns.get(session_id, [])),
                key=lambda t: t.ordinal,
            )

    def last_event(self, session_id: str) -> Event | None:
        with self._lock:
            evs = self._events.get(session_id)
            return evs[max(evs)].model_copy(deep=True) if evs else None

    def put_event(self, event: Event) -> None:
        with self._lock:
            evs = self._events.setdefault(event.session_id, {})
            if event.ordinal in evs:
                raise ConflictError(f"event ordinal {event.ordinal} already exists")
            evs[event.ordinal] = event.model_copy(deep=True)

    def list_events(self, session_id: str) -> list[Event]:
        with self._lock:
            evs = self._events.get(session_id, {})
            return [evs[k].model_copy(deep=True) for k in sorted(evs)]

    def put_anchor(self, anchor: Anchor) -> None:
        with self._lock:
            self._anchors[anchor.session_id] = anchor.model_copy(deep=True)

    def get_anchor(self, session_id: str) -> Anchor | None:
        with self._lock:
            a = self._anchors.get(session_id)
            return a.model_copy(deep=True) if a else None

    def put_report(self, session_id: str, html: str) -> None:
        with self._lock:
            self._reports[session_id] = html

    def get_report(self, session_id: str) -> str | None:
        with self._lock:
            return self._reports.get(session_id)

    def get_learning(self) -> dict:
        with self._lock:
            return {k: dict(v) for k, v in self._learning.items()}

    def put_learning(self, counts: dict) -> None:
        with self._lock:
            self._learning = {k: dict(v) for k, v in counts.items()}

    def get_quiz_batch(self) -> dict | None:
        with self._lock:
            return dict(self._quiz_batch) if self._quiz_batch else None

    def put_quiz_batch(self, day: str, rounds: list[dict]) -> None:
        with self._lock:
            self._quiz_batch = {"day": day, "rounds": [dict(r) for r in rounds]}

    def claim_turn(self, session_id: str, turn_id: str, stale_after_s: float, ttl_seconds: int | None = None) -> bool:
        """Take the session's job slot unless a turn is still running (a PENDING job older than `stale_after_s` is dead)."""
        import time

        with self._lock:
            cur = self._jobs.get(session_id)
            if cur and cur["status"] == "PENDING" and time.time() - cur["started"] < stale_after_s:
                return False
            self._jobs[session_id] = {"id": turn_id, "status": "PENDING", "started": time.time(), "result": None, "progress": None}
            return True

    def set_job_progress(self, session_id: str, job_id: str, done: int, total: int) -> None:
        with self._lock:
            cur = self._jobs.get(session_id)
            if cur and cur["id"] == job_id:
                cur["progress"] = {"done": done, "total": total}

    def get_job(self, session_id: str) -> dict | None:
        with self._lock:
            j = self._jobs.get(session_id)
            return dict(j) if j else None

    def finish_job(self, session_id: str, turn_id: str, status: str, result: dict | None) -> None:
        with self._lock:
            cur = self._jobs.get(session_id)
            if cur and cur["id"] == turn_id:
                self._jobs[session_id] = {**cur, "status": status, "result": result}

    def delete_session_data(self, session_id: str) -> None:
        """Remove transcript, events, anchors, state and report objects."""
        with self._lock:
            self._jobs.pop(session_id, None)
            self._turns.pop(session_id, None)
            self._events.pop(session_id, None)
            self._anchors.pop(session_id, None)
            self._states.pop(session_id, None)
            self._reports.pop(session_id, None)

    def list_sessions(self) -> list[Session]:
        with self._lock:
            return [s.model_copy(deep=True) for s in self._sessions.values()]

    # test helper: simulate an attacker editing storage directly
    def _raw_events(self, session_id: str) -> dict[int, Event]:
        return self._events[session_id]


def is_expired(session: Session, now: datetime) -> bool:
    return datetime.fromisoformat(session.data_retention_until) <= now
