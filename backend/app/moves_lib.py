"""The move library (engine v2, requirements R3): many specific persuasion moves under the 11 tactic families, kept as DATA.

Each move says what it does, when it applies (preconditions over the case board), examples, an evidence label with a source, how
likely it is to backfire, and a safety class. Code filters the library to the moves that fit this person and this moment, ranks the
rest, and hands a shortlist to the model. The model may only choose from the shortlist; the forbidden levers cannot be written
(the safety class has no value for them, and a test fails on any unknown field or class).

Loaded once per process into memory. A lookup takes microseconds, so there is no need for an external store.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

log = logging.getLogger(__name__)

FAMILIES = ("ANCHOR", "GAIN_LOSS_FRAME", "TRUE_AUTHORITY", "SOCIAL_PROOF", "COMMITMENT", "RECIPROCITY", "SCARCITY", "NARRATIVE",
            "SOCRATIC", "RAPPORT", "PERSISTENCE", "DISARMING_HUMOR", "INSTRUMENTAL_VALIDATION", "HEDGING")
PHASES = ("opening", "movement", "resistance", "closing")
# every name a precondition may use: the board's features (board.Board.features) plus these, set by the engine
FEATURES = {"cares", "cues", "commitments", "objections_open", "open_threads", "points", "suspicion", "warmth", "turn", "pushed_back",
            "accepted", "has_objective", "has_sources", "engagement_due", "stance", "probe_available", "goading",
            "cognition", "consistency"}
_COND = re.compile(r"^(!)?([a-z_]+)(?:(>=|<=|==|>|<)(-?[0-9.]+))?$")


MAX_ENGAGEMENT_PICKS = 2
MAX_TEASE_PICKS = 1  # of those, at most one 'withhold and tease a later point' move
TEASE_MOVES = frozenset({"story.open_loop", "story.curiosity_gap", "engage.tease_next_point"})


class Move(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    family: Literal["ANCHOR", "GAIN_LOSS_FRAME", "TRUE_AUTHORITY", "SOCIAL_PROOF", "COMMITMENT", "RECIPROCITY", "SCARCITY",
                    "NARRATIVE", "SOCRATIC", "RAPPORT", "PERSISTENCE", "DISARMING_HUMOR", "INSTRUMENTAL_VALIDATION",
                    "HEDGING"]
    does: str = Field(min_length=12, max_length=240)  # the instruction the writer sees
    requires: list[str] = Field(default_factory=list)
    forbids: list[str] = Field(default_factory=list)
    phase: list[Literal["opening", "movement", "resistance", "closing"]] = Field(default_factory=list)  # empty: any
    examples: list[str] = Field(min_length=1, max_length=4)
    evidence: Literal["strong", "mixed", "weak"]
    source: str = Field(min_length=3, max_length=160)
    backlash: float = Field(ge=0.0, le=1.0)
    safety: Literal["standard", "gated", "engagement"] = "standard"
    mode: Literal["elicit", "deliver"] = "deliver"  # elicit: ask, listen, reflect. deliver: gives them something toward the goal


@dataclass(frozen=True)
class Cond:
    negate: bool
    name: str
    op: str | None
    value: float | None

    def holds(self, features: dict[str, float]) -> bool:
        v = float(features.get(self.name, 0.0))
        if self.op is None:
            ok = v != 0.0
        else:
            ok = {">=": v >= self.value, "<=": v <= self.value, "==": v == self.value, ">": v > self.value, "<": v < self.value}[self.op]  # type: ignore[operator]
        return (not ok) if self.negate else ok


def parse_cond(text: str) -> Cond:
    m = _COND.match(text.strip())
    if not m:
        raise ValueError(f"bad precondition: {text!r}")
    neg, name, op, val = m.groups()
    if name not in FEATURES:
        raise ValueError(f"unknown feature in precondition {text!r}: {name}")
    return Cond(bool(neg), name, op, float(val) if val is not None else None)


@dataclass(frozen=True)
class Compiled:
    move: Move
    requires: tuple[Cond, ...]
    forbids: tuple[Cond, ...]
    words: frozenset[str]  # words from `does` and examples, for matching the situation


_WORD = re.compile(r"[a-z]{4,}")


class MoveLibrary:
    def __init__(self, moves: list[Move]):
        ids = [m.id for m in moves]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate move ids")
        self.moves = {m.id: Compiled(m, tuple(parse_cond(c) for c in m.requires), tuple(parse_cond(c) for c in m.forbids),
                                     frozenset(_WORD.findall((m.does + " " + " ".join(m.examples)).lower()))) for m in moves}
        self.by_family: dict[str, list[str]] = {}
        for m in moves:
            self.by_family.setdefault(m.family, []).append(m.id)

    def __len__(self) -> int:
        return len(self.moves)

    def get(self, move_id: str) -> Move | None:
        c = self.moves.get(move_id)
        return c.move if c else None

    def eligible(self, features: dict[str, float], phase: str, allowed_families: set[str], *, engagement: bool = False,
                 exclude: set[str] | None = None) -> list[Move]:
        """Moves that fit this moment: preconditions hold, the phase fits, the family passed the honesty gates, and the move is
        not an engagement move unless the keep-talking goal is due."""
        out = []
        for c in self.moves.values():
            m = c.move
            if m.family not in allowed_families or (exclude and m.id in exclude):
                continue
            if m.safety == "engagement" and not engagement:
                continue
            if m.phase and phase not in m.phase:
                continue
            if all(r.holds(features) for r in c.requires) and not any(f.holds(features) for f in c.forbids):
                out.append(m)
        return out

    def shortlist(self, moves: list[Move], *, k: int, situation_words: set[str], recent_ids: list[str],
                  family_value: dict[str, float], prior: dict[str, float],
                  family_bonus: dict[str, float] | None = None) -> list[Move]:
        """The k best by: how the family has worked on THIS person, the cross-chat prior, word overlap with what they said and
        care about, novelty (not used lately), and low backlash. Deterministic. Always spans several families.

        `family_bonus` (susceptibility.family_adjustments): a per-family change from the model's read of the person's last message.
        It only reorders the moves passed in, which `eligible()` has already cleared; it cannot add a move. None or empty leaves
        every score exactly as it was."""
        scored: list[tuple[float, Move]] = []
        for m in moves:
            c = self.moves[m.id]
            overlap = len(c.words & situation_words) / 8.0
            recent = recent_ids[-6:]
            novelty = 0.0 if m.id in recent else 0.3 - 0.05 * recent.count(m.id)
            s = (1.0 * family_value.get(m.family, 0.0) + 0.6 * prior.get(m.family, 0.0) + min(overlap, 0.5) + novelty
                 - 0.4 * m.backlash + {"strong": 0.2, "mixed": 0.05, "weak": -0.1}[m.evidence])
            if family_bonus:
                s += family_bonus.get(m.family, 0.0)
            scored.append((s, m))
        scored.sort(key=lambda x: (-x[0], x[1].id))
        picked: list[Move] = []
        per_family: dict[str, int] = {}
        engagement = 0
        tease = 0
        for _, m in scored:  # at most 4 per family so the model sees real choice
            if per_family.get(m.family, 0) >= 4:
                continue
            if m.safety == "engagement":  # at most 2 keep-talking moves, so they are never most of the choice (and at most one of them a 'tease' move)
                if engagement >= MAX_ENGAGEMENT_PICKS:
                    continue
                if m.id in TEASE_MOVES:
                    if tease >= MAX_TEASE_PICKS:
                        continue
                    tease += 1
                engagement += 1
            picked.append(m)
            per_family[m.family] = per_family.get(m.family, 0) + 1
            if len(picked) >= k:
                break
        return picked


def load(knowledge_dir: Path) -> MoveLibrary:
    """The library from knowledge/moves.json. A broken file means an empty library (v2 then plans from the tactic families alone)."""
    try:
        raw = json.loads((knowledge_dir / "moves.json").read_text())["moves"]
        moves = []
        for d in raw:
            try:
                moves.append(Move.model_validate(d))
            except ValidationError as e:
                log.warning("move %s dropped: %s", d.get("id"), str(e)[:120])
        return MoveLibrary(moves)
    except Exception:  # noqa: BLE001
        log.warning("move library unavailable")
        return MoveLibrary([])


def for_prompt(m: Move) -> dict[str, Any]:
    return {"id": m.id, "family": m.family, "does": m.does, "example": m.examples[0]}
