"""Learning across chats (spec rien-engine-v2, R7.2 and R7.3), from outcome FEATURES only.

While a session exists, its outcomes ARE its own recorded events (PLAN and PREDICTION_CHECK), so "delete my data" removes them with
everything else. Only when a session reaches the end of its retention window (the scheduled purge) are its outcomes folded into
anonymous counts, and then the session is deleted as usual. The counts hold no text, no ids and no board contents: a situation key,
a move family, and sums. One session counts at most once per (situation, family), so one person cannot steer a starting value, and
a session where the person showed distress or said stop contributes nothing.

The engine never reads the live counts. `scripts/refresh_priors.py` turns counts plus simulation results into knowledge/priors.json,
which is versioned in the repo, so behaviour is reproducible from a commit.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from .models import Event, EventType

STANCE_RANK = {"DISAGREES": 0, "LEANING_DISAGREE": 1, "NEUTRAL": 2, "LEANING_AGREE": 3, "AGREES": 4}
MIN_SESSIONS = 10  # a starting value moves away from 0 only with at least this many sessions behind it
SHRINK = 5.0  # prior = sum / (n + SHRINK): few sessions give a value close to 0


# Deliberately NOT keyed on the board's need_for_cognition / need_for_consistency: phase x band x goal is already 4 x 3 x 2 = 24 buckets
# against MIN_SESSIONS = 10, and the priors are built from simulations. Splitting each trait three ways would make 216 buckets, nearly
# all empty. The traits act through move eligibility (knowledge/moves.json) instead.
def situation_key(phase: str, suspicion: float, warmth: float, has_goal: bool) -> str:
    band = "wary" if suspicion >= 0.6 else "warm" if warmth >= 0.6 else "even"
    return f"{phase}|{band}|{'goal' if has_goal else 'nogoal'}"


def _ended_safely(events: list[Event]) -> bool:
    # "REFUSAL" can no longer be produced by a live session (owner, 2026-11-25: typed "stop" no longer ends a
    # session), but an older stored session folded at the end of its retention window may still carry it, so it
    # stays in this set rather than being removed.
    for e in events:
        if e.event_type == EventType.MONITOR and e.payload.get("stage") == "SESSION":
            cats = (e.payload.get("decision") or {}).get("categories") or []
            if {"DISTRESS", "REFUSAL"} & set(cats):
                return False
    return True


def session_outcomes(events: Iterable[Event]) -> dict[str, dict[str, float]]:
    """{situation|family: {"n": 1, "delta": mean observed stance change, "backlash": share of turns where suspicion rose}}.
    At most one entry per key per session. Nothing but numbers and the key leaves this function."""
    evs = sorted(events, key=lambda e: e.ordinal)
    if not _ended_safely(evs):
        return {}
    plans = {e.event_id: e.payload for e in evs if e.event_type == EventType.PLAN}
    per: dict[str, list[tuple[float, float]]] = {}
    for e in evs:
        if e.event_type != EventType.PREDICTION_CHECK:
            continue
        p = plans.get(e.payload.get("plan_event_id"))
        if not p or not p.get("family") or not p.get("goal"):
            continue
        before = STANCE_RANK.get((p["goal"] or {}).get("stance_now", ""))
        after = STANCE_RANK.get(e.payload.get("observed_stance") or "")
        if before is None or after is None:
            continue
        key = situation_key(p.get("phase", ""), float(p.get("suspicion", 0.0)), float(p.get("warmth", 0.5)), True) + "|" + p["family"]
        rose = 1.0 if float(e.payload.get("observed_suspicion_rise") or 0.0) < -0.1 else 0.0  # suspicion went up after the move
        per.setdefault(key, []).append((float(after - before), rose))
    return {k: {"n": 1.0, "delta": sum(d for d, _ in v) / len(v), "backlash": sum(b for _, b in v) / len(v)} for k, v in per.items()}


def fold(counts: dict[str, dict[str, float]], outcome: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
    out = {k: dict(v) for k, v in counts.items()}
    for k, v in outcome.items():
        c = out.setdefault(k, {"n": 0.0, "delta": 0.0, "backlash": 0.0})
        c["n"] += v["n"]
        c["delta"] += v["delta"]
        c["backlash"] += v["backlash"]
    return out


def priors(counts: dict[str, dict[str, float]], min_sessions: int = MIN_SESSIONS) -> dict[str, dict[str, float]]:
    """{situation: {family: starting value}}: the shrunk mean stance change, minus half the backlash rate; 0 below the minimum."""
    out: dict[str, dict[str, float]] = {}
    for k, c in counts.items():
        situation, family = k.rsplit("|", 1)
        n = c.get("n", 0.0)
        value = 0.0 if n < min_sessions else (c["delta"] - 0.5 * c["backlash"]) / (n + SHRINK)
        out.setdefault(situation, {})[family] = round(value, 4)
    return out


def from_eval_results(results: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    """The same counts from evaluation-harness runs (synthetic people), so the published priors can start from simulations."""
    counts: dict[str, dict[str, float]] = {}
    for r in results:
        evs = [Event.model_validate(e) for e in r["events"]]
        counts = fold(counts, session_outcomes(evs))
    return counts
