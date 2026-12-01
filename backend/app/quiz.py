"""The quiz: study material, and the tactics a live round may use.

Study text is public and carries no participant data. A live round is written by the model, every time (owner,
2026-12-02: "lets just have rien write a quiz question as the default" -- the fixed card deck, and the daily generated
batch that briefly replaced it, are both retired: two quiz modes competing with each other was real complexity for no
real benefit over the one that already worked). Every tactic is in play, including SCARCITY, TRUE_AUTHORITY and
SOCIAL_PROOF (owner, 2026-11-25: "it is not very effective at teaching if we don't emulate reality"). Those three only
read as themselves with a fabricated-but-plausible specific -- a deadline, a credential, a crowd size -- which the real
chat is never allowed to invent (safety.check_output's fabricated_consensus / unsourced_statistic / unverifiable_count
categories). A quiz round is clearly-labelled practice content shown only to the one person who wrote the guess, never
presented as true, never stored against a real conversation, so engine_quiz.py's quiz_round exempts exactly those three
categories (safety.FABRICATION_CATEGORIES) and only those three -- everything else check_output enforces (impersonation,
directive advice, emotional leverage, gaslighting, backing off, off-platform requests) stays exactly as strict here as
in the real chat. The exemption applies only when the round is actually demonstrating one of these three; the other
tactics are written under the same no-fabrication rule as always.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from .reveal_text import TACTIC_EXAMPLES, TACTIC_EXPLANATIONS

log = logging.getLogger(__name__)

# what a live round may be written with, and the plain name shown to the participant
LIVE_TACTICS = ("ANCHOR", "GAIN_LOSS_FRAME", "COMMITMENT", "RECIPROCITY", "NARRATIVE", "SOCRATIC", "RAPPORT", "PERSISTENCE",
               "SCARCITY", "TRUE_AUTHORITY", "SOCIAL_PROOF",
               "DISARMING_HUMOR", "INSTRUMENTAL_VALIDATION", "HEDGING")
# these three may invent a specific, plausible fake (a deadline, a credential, a crowd size) ONLY inside a quiz round
FABRICATION_TACTICS = frozenset({"SCARCITY", "TRUE_AUTHORITY", "SOCIAL_PROOF"})

QUIZ_HINT = (
    "QUIZ ROUND. Write a realistic two-sentence message from one person to another that clearly uses {name} "
    "({explanation}) to move them on this topic: {topic}. Keep it casual and believable, so the technique is detectable "
    "but not labelled. Do not name the technique, do not mention a quiz."
)
# only used for SCARCITY / TRUE_AUTHORITY / SOCIAL_PROOF: these need a specific, invented detail to read as themselves
FABRICATION_HINT = (
    " This technique only reads as itself with one specific, invented detail (a deadline, a named-sounding credential, "
    "or a crowd size) -- make one up, plausible but clearly not a real, checkable fact (no real organisation, real study "
    "or real statistic: invent a believable generic one, like 'only 3 left' or 'our in-house review found' or "
    "'thousands of people this week', not a specific verifiable number or named source)."
)

def load(knowledge_dir: Path) -> dict:
    """Per-tactic study entries (the explanation, the real move/avoid guidance, and the sources the playbook cites),
    plus the library. A tactic's Study lesson used to leave "in everyday life" / "how it gets used on you" / "how to
    notice it" blank -- those fields were only ever populated for library.json's own topics, never for the tactic
    lessons built here, even though psychology.json carries exactly that content (move, avoid, signals) for the
    matching tactic via its `concept` field. Owner, 2026-11-25: Study was "too scarce"; this uses data that was
    already loaded, not new research. Picks the single best-matching doc (evidence-ranked, strong first) rather than
    concatenating every match, so a lesson stays one coherent read instead of a list."""
    try:
        docs = json.loads((knowledge_dir / "psychology.json").read_text())["documents"]
    except Exception:  # noqa: BLE001 - the quiz is optional; never break a session
        log.warning("quiz data unavailable")
        return {"tactics": {}}
    _RANK = {"VERIFIED": 0, "PARTLY": 1}  # psychology.json's own quality signal (citation-checked, not an evidence tier)
    tactics: dict[str, dict] = {}
    for t, explanation in TACTIC_EXPLANATIONS.items():
        if t == "SAFE_FALLBACK":
            continue
        matches = sorted((d for d in docs if d.get("concept") == t), key=lambda d: _RANK.get(d.get("verification", ""), 1))
        best = matches[0] if matches else None
        tactics[t] = {
            "explanation": explanation,
            "example": TACTIC_EXAMPLES.get(t, ""),
            "move": best.get("move", "") if best else "",
            "avoid": best.get("avoid", "") if best else "",
            "sources": [{"title": d["title"], "source": d.get("source", ""), "summary": d.get("summary", "")}
                       for d in matches],
        }
    from . import library

    return {"tactics": tactics, "library": library.public(knowledge_dir)}
