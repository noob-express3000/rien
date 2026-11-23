"""The psychology playbook: documented persuasion techniques, picked per reply to fit the moment.

Selection is deterministic (no model call, no latency): the conversation phase, the chosen tactic, the person's own
words and what was used recently decide which 2-3 entries the writer sees. Every pick is recorded on the TACTIC event
and listed, with its source, in the reveal. Loading never fails a session: a missing file means an empty playbook.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

log = logging.getLogger(__name__)
_WORD = re.compile(r"[a-z]{3,}")

OPENING, MOVEMENT, RESISTANCE, CLOSING = "opening", "movement", "resistance", "closing"
_HOSTILE = re.compile(
    r"\b(?:piss off|shut up|whatever|not convincing|don'?t care|boring|nah|no way|wrong|nonsense|"
    r"bs|bullshit|stupid|dumb|that'?s what they want|weak|trash|slop|garbage|useless|pathetic|"
    r"lame|disappoint\w*|losing (?:you|me)|not living up|not good enough|fail\w*|crap|rubbish|"
    r"dumbass|idiot\w*|clown\w*|joke\b)\b", re.I)
_AGREE = re.compile(r"\b(?:agree|fair|true|good point|makes sense|you'?re right|i see|ok sure|yeah ok|convinced)\b", re.I)


def phase(turn_number: int, has_objective: bool, stance: str | None, text: str) -> str:
    """Where the conversation is, from signals already recorded this turn."""
    if _HOSTILE.search(text) or stance in ("DISAGREES", "LEANING_DISAGREE"):
        return RESISTANCE
    if stance == "AGREES" or _AGREE.search(text):
        return CLOSING
    if not has_objective or turn_number <= 1:
        return OPENING
    return MOVEMENT


class Playbook:
    def __init__(self, knowledge_dir: Path):
        self.docs: list[dict] = []
        try:
            data = json.loads((knowledge_dir / "psychology.json").read_text())
            self.docs = [d for d in data.get("documents", []) if d.get("move")]
        except Exception:  # noqa: BLE001 - a session must never fail because the playbook is missing
            log.warning("psychology playbook unavailable; continuing without it")
            self.docs = []

    def get(self, document_id: str) -> dict | None:
        return next((d for d in self.docs if d["document_id"] == document_id), None)

    def select(self, *, phase_name: str, tactic: str | None, text: str, recent_ids: list[str],
               k: int = 2) -> list[dict]:
        """2-3 entries that fit this moment. Scored by phase, tactic match and word overlap; recent picks decay."""
        if not self.docs:
            return []
        tokens = set(_WORD.findall(text.lower()))
        recent = list(recent_ids)
        scored: list[tuple[float, dict]] = []
        for d in self.docs:
            score = 0.0
            phases = d.get("phase", [])
            if phase_name in phases or "any" in phases:
                score += 3.0
            if tactic and d.get("concept") == tactic:
                score += 4.0
            sig = set(_WORD.findall(d.get("signals", "").lower()))
            score += 1.5 * len(tokens & sig)
            if d["document_id"] in recent:
                score -= 2.5  # seen it lately: let something else lead, but it can still win if it fits best
            if score > 0:
                scored.append((score, d))
        scored.sort(key=lambda x: (-x[0], x[1]["document_id"]))
        return [d for _, d in scored[:k]]


def for_prompt(docs: list[dict]) -> list[dict]:
    """Compact view handed to the writer: the technique and how to use it, not the citation."""
    return [{"technique": d["title"], "do": d["move"], "watch_out": d.get("avoid", "")} for d in docs]
