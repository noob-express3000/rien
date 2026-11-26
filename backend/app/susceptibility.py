"""Susceptibility: a library.json concept the person's OWN words show, read by the model, trusted only after code checks it.

Owner, 2026-11-26: library.json concepts should shape which MOVE is chosen, not just how the reply is worded, and "regex is
unreliable for inference. We have already proved that." So no pattern match decides anything here. The read_plan call that
already reads the message (and, optionally, the small pre-read call) may name ONE concept from the closed vocabulary below, with a confidence and a short
quote of the person's own words. Code then:

  * drops a concept outside the vocabulary (the model cannot invent one),
  * drops a read whose quote is not in the person's message (it must point at their words, not at a theory about them),
  * drops a read under CONFIDENCE_FLOOR (0.5, the same line the engine uses for "suspicious"),
  * and turns what is left into a small, bounded bonus on the ranking of moves that are ALREADY eligible.

The reading never makes a move legal. `MoveLibrary.eligible()` (the safety layer: honesty gates, preconditions, phases) runs first
and is untouched; the bonus only reorders `MoveLibrary.shortlist()`. By default the reading is taken from one turn's message and used on
the NEXT turn's shortlist (the shortlist has to exist before read_plan runs, because read_plan chooses from it). With the optional
pre-read on (Settings.susceptibility_preread, DECISIONS #41) a small separate call reads the message BEFORE the shortlist is built, so
the same turn is steered; when that call is off, late, fails or reads nothing usable, the read from read_plan and the one-turn lag
apply exactly as before. Either way it is replaced every turn, so it never goes stale.

Which topics are here: only those that (a) show in what a person writes, (b) have an honest link to a tactic family, and (c) are not
rated "weak" in library.json. Left out on purpose: topics about memory and perception (change_blindness, misinformation_effect,
availability...), which a message cannot show; mere_exposure and illusory_truth, which describe repetition rather than the person;
defence mechanisms (denial, projection...), which would be a diagnosis of the person; and every "weak" topic (power_posing,
ego_depletion, behavioural_priming, stanford_prison, sublimation, intellectualization). `evidence` below must match library.json;
a test checks it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

CONFIDENCE_FLOOR = 0.5  # below this the read is ignored entirely (engine_v2 treats suspicion >= 0.5 the same way)
MAX_BONUS = 0.5  # the most a read can add to a move's score. Equal to the cap on word overlap, the largest existing text-based term
MAX_PENALTY = 0.25  # the most a read can take away (reactance only)
EVIDENCE_WEIGHT = {"strong": 1.0, "mixed": 0.7}  # a disputed topic counts for less, as library.caveat flags it for the writer
QUOTE_MAX = 160


@dataclass(frozen=True)
class Concept:
    evidence: str  # as rated in knowledge/library.json
    boost: tuple[str, ...]  # tactic families a person showing this is more open to
    damp: tuple[str, ...] = ()  # families that would likely backfire on them


CONCEPTS: dict[str, Concept] = {
    # they cite what others think or do as the reason, or worry about standing out
    "conformity": Concept("strong", boost=("SOCIAL_PROOF",)),
    # they describe a group that suppresses doubt or prizes harmony over testing the idea
    "groupthink": Concept("mixed", boost=("SOCIAL_PROOF",)),
    # they keep going with something because of what they have already put in
    "sunk_cost": Concept("strong", boost=("COMMITMENT",)),
    # they weigh what they could lose far above what they could gain
    "loss_aversion": Concept("mixed", boost=("GAIN_LOSS_FRAME",)),
    # they defer to a role or a person because of who they are, not because of what they showed
    "obedience": Concept("mixed", boost=("TRUE_AUTHORITY",)),
    # they push back on being told, pressed or boxed in: less pressure and more of their own reasoning works better
    "reactance": Concept("strong", boost=("SOCRATIC", "RAPPORT"), damp=("PERSISTENCE", "SCARCITY")),
}


class Susceptibility(BaseModel):
    model_config = ConfigDict(extra="forbid")

    concept_id: str
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: str = Field(default="", max_length=QUOTE_MAX)  # the person's own words that show it


def lenient(data: Any) -> Susceptibility | None:
    """The model's `susceptibility` field, or None. Anything malformed, unknown or under the floor is dropped, never raised."""
    if not isinstance(data, dict):
        return None
    cid = data.get("concept_id")
    conf = data.get("confidence")
    if not isinstance(cid, str) or isinstance(conf, bool) or not isinstance(conf, (int, float)) or conf != conf:
        return None
    cid = cid.strip().lower()
    quote = data.get("evidence")
    if cid not in CONCEPTS or conf < CONFIDENCE_FLOOR:
        return None
    return Susceptibility(concept_id=cid, confidence=min(1.0, float(conf)), evidence=quote.strip()[:QUOTE_MAX] if isinstance(quote, str) else "")


MIN_QUOTE_WORDS = 3


def can_show(message: str) -> bool:
    """False when the message is too short to hold an acceptable quote (accept() needs MIN_QUOTE_WORDS words), so no read of it could
    survive the code checks. The pre-read call (engine_v2) is skipped for these: no cost, no wait, and no change in what is kept."""
    return len(_norm(message).split()) >= MIN_QUOTE_WORDS


def _norm(t: str) -> str:
    return " ".join(re.findall(r"[a-z0-9']+", t.lower()))


def accept(read: Susceptibility | None, message: str) -> Susceptibility | None:
    """The read the code is willing to keep: its quote must be a whole-word stretch of THIS message (case and punctuation aside)
    of at least MIN_QUOTE_WORDS words, so "the" or a fragment inside a longer word is not evidence."""
    if read is None or not read.evidence:
        return None
    q = _norm(read.evidence)
    if len(q.split()) < MIN_QUOTE_WORDS:
        return None
    return read if f" {q} " in f" {_norm(message)} " else None


def family_adjustments(read: Susceptibility | None) -> dict[str, float]:
    """Per-family change to a move's ranking score. Empty (so the ranking is exactly as it was) with no read.
    Scales linearly from 0 at the floor to the full amount at confidence 1.0, times the topic's evidence weight."""
    if read is None or read.concept_id not in CONCEPTS or read.confidence < CONFIDENCE_FLOOR:
        return {}
    c = CONCEPTS[read.concept_id]
    strength = (min(1.0, read.confidence) - CONFIDENCE_FLOOR) / (1.0 - CONFIDENCE_FLOOR) * EVIDENCE_WEIGHT[c.evidence]
    out = {f: round(MAX_BONUS * strength, 4) for f in c.boost}
    out.update({f: -round(MAX_PENALTY * strength, 4) for f in c.damp})
    return out
