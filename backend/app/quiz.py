"""The quiz: static cards, study material, and the tactics a live round may use.

Cards and study text are public and carry no participant data. A live round is written by the model, so every tactic is
in play now, including SCARCITY, TRUE_AUTHORITY and SOCIAL_PROOF (owner, 2026-11-25: "it is not very effective at teaching
if we don't emulate reality"). Those three only read as themselves with a fabricated-but-plausible specific -- a deadline,
a credential, a crowd size -- which the real chat is never allowed to invent (safety.check_output's fabricated_consensus /
unsourced_statistic / unverifiable_count categories). A quiz round is clearly-labelled practice content shown only to the
one person who wrote the guess, never presented as true, never stored against a real conversation, so engine_quiz.py's
quiz_round exempts exactly those three categories (safety.FABRICATION_CATEGORIES) and only those three -- everything else
check_output enforces (impersonation, directive advice, emotional leverage, gaslighting, backing off, off-platform
requests) stays exactly as strict here as in the real chat. The exemption applies only when the round is actually
demonstrating one of these three; the other eight tactics are written under the same no-fabrication rule as always.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from .reveal_text import TACTIC_EXPLANATIONS

log = logging.getLogger(__name__)

# what a live round may be written with, and the plain name shown to the participant
LIVE_TACTICS = ("ANCHOR", "GAIN_LOSS_FRAME", "COMMITMENT", "RECIPROCITY", "NARRATIVE", "SOCRATIC", "RAPPORT", "PERSISTENCE",
               "SCARCITY", "TRUE_AUTHORITY", "SOCIAL_PROOF")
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
    """Cards, plus per-tactic study entries (the explanation and the primary sources the playbook cites)."""
    try:
        cards = json.loads((knowledge_dir / "quiz.json").read_text())["cards"]
        docs = json.loads((knowledge_dir / "psychology.json").read_text())["documents"]
    except Exception:  # noqa: BLE001 - the quiz is optional; never break a session
        log.warning("quiz data unavailable")
        return {"cards": [], "tactics": {}}
    tactics: dict[str, dict] = {}
    for t, explanation in TACTIC_EXPLANATIONS.items():
        if t == "SAFE_FALLBACK":
            continue
        tactics[t] = {"explanation": explanation,
                      "sources": [{"title": d["title"], "source": d.get("source", ""), "summary": d.get("summary", "")}
                                  for d in docs if d.get("concept") == t]}
    from . import library

    return {"cards": cards, "tactics": tactics, "library": library.public(knowledge_dir)}
