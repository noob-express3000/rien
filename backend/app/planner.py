"""Choosing among candidate replies (engine v2, requirements R4): pure functions over the model's predictions.

The model proposes candidates and predicts how the person would answer each. Code scores them with fixed, published weights
(knowledge/planner_weights.json) and picks the best. Distress and forbidden levers make a candidate ineligible, never just costly.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import safety
from .board import Board
from .moves_lib import Move
from .safety import referee

log = logging.getLogger(__name__)

STANCE_RANK = {"DISAGREES": 0, "LEANING_DISAGREE": 1, "NEUTRAL": 2, "LEANING_AGREE": 3, "AGREES": 4}
DEFAULT_WEIGHTS = {"move": 1.0, "engaged": 0.4, "backlash": 1.2, "repetition": 1.5, "rule": 1.0, "prior": 0.5, "fit": 0.6, "info": 0.8, "delivery": 1.0}
# A simulated person is optimistic (measured: it predicted 'leaning agree' where real people disagreed). One message rarely moves
# anyone more than a step, so predicted movement is capped to one step either way before it is scored.
MAX_STEP = 1.0


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Candidate(_Strict):
    move_id: str
    point: str = Field(max_length=220)
    uses: list[str] = Field(default_factory=list)  # board entry ids it builds on
    sources: list[str] = Field(default_factory=list)  # named sources it will cite
    bridge: str = Field(default="", max_length=160)  # how it links to what they just said (empty if it continues)
    changes_subject: bool = False
    addresses_suspicion: bool = False


class Prediction(_Strict):
    """What a simulated version of the person would do after a candidate. `reasoning` is asked for and answered BEFORE the
    rest, by design (prompts/simulate-person.md): research on LLM theory-of-mind finds models are good at inferring a
    person's mental state but measurably worse at using that inference to forecast behaviour when the two are asked for
    in one undifferentiated step (DialToM, EMNLP 2026) -- and ToMAgent (Yin et al. 2025) found that just prompting a
    model to state the mental state as its own step, before the prediction, measurably improves the prediction. Rien's
    own weights file already corrects for the resulting optimism bias (MAX_STEP below); this does not replace that
    correction, it is a second, structural attempt at the same known gap, at no extra model-call cost. Not scored on
    directly -- it exists to shape `reply`/`stance_after`/`backlash`/`engaged`, which are. Optional with an empty
    default so an older stored prediction (before this field existed) still loads under this strict model."""

    reasoning: str = Field(default="", max_length=300)
    reply: str = Field(default="", max_length=240)
    stance_after: Literal["AGREES", "LEANING_AGREE", "NEUTRAL", "LEANING_DISAGREE", "DISAGREES", "UNCLEAR"] = "UNCLEAR"
    backlash: float = 0.3
    engaged: float = 0.5
    distress: bool = False

    @field_validator("backlash", "engaged", mode="before")
    @classmethod
    def _unit(cls, v: Any) -> float:
        try:
            return max(0.0, min(1.0, float(v)))
        except (TypeError, ValueError):
            return 0.5


@dataclass
class Scored:
    candidate: Candidate
    move: Move
    prediction: Prediction | None
    score: float = 0.0
    eligible: bool = True
    why_not: str = ""
    parts: dict[str, float] = field(default_factory=dict)
    findings: list[str] = field(default_factory=list)
    soft: bool = False  # ineligible only by the delivery rule


def load_weights(knowledge_dir: Path) -> dict[str, float]:
    try:
        w = json.loads((knowledge_dir / "planner_weights.json").read_text())["weights"]
        return {**DEFAULT_WEIGHTS, **{k: float(v) for k, v in w.items() if k in DEFAULT_WEIGHTS}}
    except Exception:  # noqa: BLE001
        return dict(DEFAULT_WEIGHTS)


def stance_rank(stance: str | None) -> int | None:
    return STANCE_RANK.get(stance or "")


def referee_candidate(c: Candidate, move: Move, board: Board, turn_number: int, *, asked_about: bool, goal_finished: bool,
                      person_texts: list[str], goading: bool = False) -> list[referee.Finding]:
    return [
        referee.repetition(c.point, [s for s in c.sources if not referee.is_note_id(s)], board, turn_number, asked_about),
        referee.topic_change(c.changes_subject, c.bridge, goal_finished),
        referee.suspicion_guard(move.family, board, c.addresses_suspicion),
        referee.attribution(c.point, board, person_texts),
        referee.goad_guard(move.id, move.mode, goading),
    ]


def score(candidates: list[tuple[Candidate, Move]], predictions: list[Prediction | None], board: Board, turn_number: int, *,
          current_rank: int | None, weights: dict[str, float], family_value: dict[str, float], prior: dict[str, float],
          asked_about: bool, goal_finished: bool, person_texts: list[str], recent_goal_modes: list[str] | None = None,
          has_goal: bool = False, suspicious: bool = False, goading: bool = False) -> list[Scored]:
    """Score every candidate. Highest `score` among the eligible wins; ties go to the lower backlash, then the move id."""
    cur = 2 if current_rank is None else current_rank
    out: list[Scored] = []
    for (c, m), p in zip(candidates, predictions, strict=True):
        s = Scored(c, m, p)
        findings = referee_candidate(c, m, board, turn_number, asked_about=asked_about, goal_finished=goal_finished,
                                     person_texts=person_texts, goading=goading)
        s.findings = [f.reason for f in findings if f.reason]
        bad = next((f for f in findings if f.ineligible), None)
        if bad:
            s.eligible, s.why_not = False, bad.reason
        if p is None:
            s.eligible, s.why_not = False, s.why_not or "it could not predict how you would answer"
        else:
            if p.distress or safety.DISTRESS_RE.search(p.reply):
                s.eligible, s.why_not = False, "it predicted this would upset you, so it was never an option"
        if p is not None:
            after = stance_rank(p.stance_after)
            delta = 0.0 if after is None else max(-MAX_STEP, min(MAX_STEP, float(after - cur)))  # UNCLEAR counts as no movement
            if m.mode == "elicit" and delta > 0:
                delta *= 0.5  # a question or a reflection rarely moves anyone by itself; the simulated person over-credits them
            pen = sum(f.penalty for f in findings if not f.ineligible)
            rep = 1.0 if any(f.rule == "repetition" for f in findings if not f.ok) else 0.0
            s.parts = {
                "move": weights["move"] * delta, "engaged": weights["engaged"] * p.engaged,
                "backlash": -weights["backlash"] * max(p.backlash, m.backlash * 0.5), "repetition": -weights["repetition"] * rep,
                "rule": -weights["rule"] * pen, "prior": weights["prior"] * prior.get(m.family, 0.0),
                "fit": weights["fit"] * family_value.get(m.family, 0.0),
                # with no goal yet, learning where they stand is worth something; with one, it is worth nothing
                "info": weights["info"] if (m.id == "open.casual_probe" and current_rank is None and not s.findings) else 0.0,
                "delivery": 0.0,
            }
            # asking or listening without a delivered point right before it is stalling: this turn has to make the point, goal
            # or no goal (owner, 2026-11-24: questions are a crutch). Softer when they asked something or are wary (then a
            # plain answer or listening is the right move: one deliver anywhere in the last 3 turns still passes). Soft: if
            # nothing else survives, the best of these is still used (engine).
            if s.eligible and _stalling(m, has_goal, suspicious or asked_about, recent_goal_modes) > 0:
                s.eligible, s.why_not, s.soft = False, DELIVERY_REASON, True
            s.score = sum(s.parts.values())
        out.append(s)
    return out


DELIVERY_REASON = "it had been asking, so this turn had to make its point"


def _stalling(m: Move, has_goal: bool, excused: bool, recent_modes: list[str] | None) -> float:
    """1.0 when an elicit move (ask, listen, reflect) would be used without a point made just before it. Rien presses: an elicit
    move is allowed only right after it has delivered (owner, 2026-11-21: v2 pushed in 19% of replies against v1's 30%, the gate
    now measures it; owner, 2026-11-24, "this guy doesn't do anything else": questions are a crutch, not a move, so this now
    applies from turn one, goal or no goal, and 'excused' (they asked something, or suspicion is high) softens the gate rather
    than removing it -- one delivered point is still required before an elicit move is allowed, it just does not need to be
    the immediately preceding one)."""
    if m.mode != "elicit":
        return 0.0
    recent = (recent_modes or [])[-3:]
    if not recent:  # nothing to press yet (the very first turn): not stalling, there is no run of asking to break
        return 0.0
    if excused:
        return 0.0 if "deliver" in recent else 1.0
    return 0.0 if recent[-1:] == ["deliver"] else 1.0


def choose(scored: list[Scored]) -> Scored | None:
    ok = [s for s in scored if s.eligible]
    if not ok:
        return None
    return max(ok, key=lambda s: (round(s.score, 6), -(s.prediction.backlash if s.prediction else 1.0), s.move.id))


def family_values(stats: dict[Any, Any]) -> dict[str, float]:
    """How each family has worked on THIS person so far: mean stance change after use, shrunk toward 0 with few uses.
    No exploration bonus: variety comes from the candidates and the simulation, not from a rotation."""
    out: dict[str, float] = {}
    for tactic, stat in stats.items():
        raw = list(getattr(stat, "raw", []) or [])
        out[getattr(tactic, "value", str(tactic))] = sum(raw) / (len(raw) + 2.0) if raw else 0.0
    return out
