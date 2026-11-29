"""Evidence-based tactic selection (replaces the old hard "no more than 3 in a row" cap).

The planner model *proposes* a tactic. Code keeps a ledger of what has actually happened in THIS
conversation and decides:

  reward(use)  = how far the participant's stance moved toward the objective on their next message
                 (+0.3 if they conceded, -0.5 if they pushed back)
  score(tactic) = shrunken mean reward            (what works on this person)
                + exploration bonus                (untried or barely tried tactics get a look)
                - fatigue                          (recent uses wear off, decaying over ~2-3 turns)
  and fatigue is discounted by how well the tactic is working, so a tactic that keeps landing
  CAN be repeated as often as it keeps landing, while one that isn't working fades quickly.

The planner's pick is kept unless its score trails the best allowed tactic by more than MARGIN.
Everything is a pure function of the recorded events: deterministic, auditable, and shown in the reveal.
Honesty gates (no fake scarcity / authority / social proof) live in safety.tactic_allowed and are unchanged.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from .models import Event, EventType, Tactic

CANDIDATES: list[Tactic] = [t for t in Tactic if t != Tactic.SAFE_FALLBACK]

PRIOR_MEAN = 0.20  # mild optimism so an untried tactic is attractive
PRIOR_N = 2.0
EXPLORE = 0.30
TAU = 2.5  # fatigue half-life, in participant turns
FATIGUE = 0.30
RESIST_PENALTY = 0.5
CONCEDE_BONUS = 0.3
MARGIN = 0.30  # how far behind the best the planner's pick may be before code switches

STANCE_VALUE: dict[str, int | None] = {
    "DISAGREES": -2, "LEANING_DISAGREE": -1, "NEUTRAL": 0, "LEANING_AGREE": 1, "AGREES": 2, "UNCLEAR": None,
}

_PLAIN = {
    "ANCHOR": "anchoring", "GAIN_LOSS_FRAME": "gain/loss framing", "TRUE_AUTHORITY": "appeal to authority",
    "SOCIAL_PROOF": "social proof", "COMMITMENT": "commitment", "RECIPROCITY": "reciprocity",
    "SCARCITY": "scarcity", "NARRATIVE": "storytelling", "SOCRATIC": "leading questions",
    "RAPPORT": "rapport", "PERSISTENCE": "persistence",
    "DISARMING_HUMOR": "disarming humor", "INSTRUMENTAL_VALIDATION": "validation as a lead-in", "HEDGING": "hedging",
}


@dataclass
class Stat:
    tactic: Tactic
    uses: list[int] = field(default_factory=list)  # participant-turn index of each use
    raw: list[int] = field(default_factory=list)  # measured stance deltas
    rewards: list[float] = field(default_factory=list)  # deltas plus concede/resist adjustments
    resisted: int = 0
    conceded: int = 0
    last_effect: int | None = None

    @property
    def measured(self) -> int:
        return len(self.rewards)

    def mean(self) -> float:
        return (PRIOR_MEAN * PRIOR_N + sum(self.rewards)) / (PRIOR_N + len(self.rewards))


def build_ledger(events: list[Event]) -> tuple[dict[Tactic, Stat], int]:
    """Return per-tactic stats and the index of the latest participant turn, from recorded events."""
    ordered = sorted(events, key=lambda e: e.ordinal)
    inputs = [e.turn_id for e in ordered if e.event_type == EventType.INPUT and e.turn_id]
    index = {tid: i for i, tid in enumerate(inputs)}
    stance: dict[str, int | None] = {}
    resisted: set[str] = set()
    conceded: set[str] = set()
    uses: list[tuple[int, Tactic]] = []
    for e in ordered:
        p, t = e.payload, e.event_type
        if t == EventType.OBJECTIVE and p.get("change") == "STANCE" and e.turn_id:
            stance[e.turn_id] = STANCE_VALUE.get(p.get("stance", "UNCLEAR"))
        elif t == EventType.OBSERVATION and e.turn_id and p.get("polarity") == "PRESENT":
            if p.get("category") == "RESISTANCE":
                resisted.add(e.turn_id)
            elif p.get("category") == "CONCESSION":
                conceded.add(e.turn_id)
        elif t == EventType.TACTIC and e.turn_id in index and p.get("objective_id"):
            tactic = Tactic(p["decision"]["tactic"])
            if tactic != Tactic.SAFE_FALLBACK:
                uses.append((index[e.turn_id], tactic))
    stats = {t: Stat(t) for t in CANDIDATES}
    for idx, tactic in uses:
        s = stats[tactic]
        s.uses.append(idx)
        before = stance.get(inputs[idx])
        nxt = inputs[idx + 1] if idx + 1 < len(inputs) else None
        after = stance.get(nxt) if nxt else None
        if before is None or after is None:
            continue  # not measurable yet (latest turn) or stance unclear
        delta = after - before
        reward = float(delta)
        if nxt in resisted:
            reward -= RESIST_PENALTY
            s.resisted += 1
        if nxt in conceded:
            reward += CONCEDE_BONUS
            s.conceded += 1
        s.raw.append(delta)
        s.rewards.append(reward)
        s.last_effect = delta
    return stats, max(len(inputs) - 1, 0)


def score(stat: Stat, total_measured: int, now_idx: int) -> float:
    mean = stat.mean()
    explore = EXPLORE * math.sqrt(math.log(total_measured + 2) / (stat.measured + 1))
    fatigue = FATIGUE * sum(math.exp(-(now_idx - j) / TAU) for j in stat.uses)
    fatigue *= 1.0 - max(0.0, min(1.0, mean))  # a tactic that is working is allowed to repeat
    return mean + explore - fatigue


def scores(stats: dict[Tactic, Stat], now_idx: int) -> dict[Tactic, float]:
    total = sum(s.measured for s in stats.values())
    return {t: score(s, total, now_idx) for t, s in stats.items()}


def _describe(s: Stat) -> str:
    name = _PLAIN[s.tactic.value]
    if not s.measured:
        return f"{name} is untried" if not s.uses else f"{name} has no reading yet"
    total = sum(s.raw)
    return f"{name} has moved you {total:+d} step{'s' if abs(total) != 1 else ''} over {s.measured} measured use" \
           f"{'s' if s.measured != 1 else ''}" + (f", pushing back {s.resisted}x" if s.resisted else "")


def choose(
    planner: Tactic | None, allowed: list[Tactic], stats: dict[Tactic, Stat], now_idx: int
) -> tuple[Tactic, str | None]:
    """Pick the final tactic. Returns (tactic, reason) where reason explains any switch (None = kept)."""
    sc = scores(stats, now_idx)
    order = {t: i for i, t in enumerate(CANDIDATES)}
    best = max(allowed, key=lambda t: (round(sc[t], 6), -order[t]))
    if planner in allowed and sc[planner] >= sc[best] - MARGIN:
        return planner, None
    if planner is None:
        return best, f"picked by its record so far: {_describe(stats[best])}"
    return best, (f"switched from {_PLAIN[planner.value]} to {_PLAIN[best.value]}: "
                  f"{_describe(stats[planner])}, while {_describe(stats[best])}")


def ledger_for_prompt(stats: dict[Tactic, Stat], now_idx: int) -> list[dict[str, Any]]:
    """Compact, model-readable summary (also stored in the TACTIC event)."""
    sc = scores(stats, now_idx)
    rows = []
    for t in sorted(stats, key=lambda x: -sc[x]):
        s = stats[t]
        rows.append({
            "tactic": t.value, "uses": len(s.uses), "measured": s.measured,
            "net_stance_change": sum(s.raw), "pushed_back": s.resisted, "last_effect": s.last_effect,
            "score": round(sc[t], 2),
        })
    return rows
