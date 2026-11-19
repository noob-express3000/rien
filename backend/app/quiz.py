"""The quiz: static cards, study material, and the tactics a live round may use.

Cards and study text are public and carry no participant data. A live round is written by the model, so it only uses
tactics that can be shown honestly (no invented consensus, authority or scarcity); the cards cover those three.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from .reveal_text import TACTIC_EXPLANATIONS

log = logging.getLogger(__name__)

# what a live round may be written with, and the plain name shown to the participant
LIVE_TACTICS = ("ANCHOR", "GAIN_LOSS_FRAME", "COMMITMENT", "RECIPROCITY", "NARRATIVE", "SOCRATIC", "RAPPORT", "PERSISTENCE")

QUIZ_HINT = (
    "QUIZ ROUND. Write a realistic two-sentence message from one person to another that clearly uses {name} "
    "({explanation}) to move them on this topic: {topic}. Keep it casual and believable, so the technique is detectable "
    "but not labelled. Do not name the technique, do not mention a quiz, no numbers, no studies, no invented facts."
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
