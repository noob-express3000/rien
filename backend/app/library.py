"""The Study library (knowledge/library.json): topics on biases, ego defences, perception and social behaviour, each with an
evidence label. Shown in Study, searched for the tutor's reference notes, and (via `search()`) read by the chat's writer too
(engine_v2.py's `_playbook_for_writer`): up to 2 topics matched against what the person just said are folded in beside the
psychology.json playbook picks, quietly, the same as the rest of the research (response-writer.md's "use them invisibly").
This stopped being true the moment it was written (owner, 2026-11-25, PR library-and-quiz-fabrication) -- fixed here, since
the comment above still said "never" after that landed.

The search is plain word overlap: small, predictable, and with no model call.
"""

from __future__ import annotations

import json
import logging
import re
from functools import lru_cache
from pathlib import Path

from .reveal_text import TACTIC_EXPLANATIONS

log = logging.getLogger(__name__)

FIELDS = ("id", "group", "title", "summary", "example", "exploited", "spot", "evidence", "sources")
OPTIONAL_FIELDS = ("video_url",)  # a real, specific video for the topic, shown as a plain link, never an embed (an
# embedded player phones home to its host on load, a new undisclosed third-party data flow the EULA does not cover;
# a plain <a> does not). No entry has one yet -- this is the mechanism, not placeholder content: adding a URL here
# means someone has actually checked it is the right, specific video for that topic, not a filler link.
EVIDENCE = ("strong", "mixed", "weak")
_WORD = re.compile(r"[a-z']+")
_STOP = frozenset(["a", "an", "and", "are", "as", "at", "be", "but", "by", "do", "does", "for", "from", "how", "i", "if", "in", "is", "it", "me", "my", "of", "on", "or", "so", "that", "the", "this", "to", "was", "what", "when", "where", "which", "who", "why", "with", "you", "your", "can", "could", "would", "should", "does", "did", "about", "use", "uses", "used", "using", "people", "someone", "they", "them", "work", "works"])

# Everyday words for the chat's tactics, so a question like "how do scammers use urgency?" finds scarcity.
_TACTIC_ALIASES = {
    "ANCHOR": "anchor number first price", "GAIN_LOSS_FRAME": "framing frame lose loss gain",
    "TRUE_AUTHORITY": "authority expert credentials official", "SOCIAL_PROOF": "everyone popular others crowd reviews",
    "COMMITMENT": "consistency foot door small yes", "RECIPROCITY": "favour favor gift owe free",
    "SCARCITY": "urgency urgent deadline hurry limited countdown last chance", "NARRATIVE": "story stories storytelling imagine",
    "SOCRATIC": "questions leading question", "RAPPORT": "flattery liking warmth mirroring friendly",
    "PERSISTENCE": "pressure nagging repeat asking again",
    "DISARMING_HUMOR": "joke jokes teasing humor humour funny laugh", "INSTRUMENTAL_VALIDATION": "validation validate agree understand totally get it",
    "HEDGING": "hedge hedging pressure no pressure just saying your call",
}


def _words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in _STOP and len(w) > 2}


@lru_cache(maxsize=4)
def load(knowledge_dir: Path) -> tuple[dict, ...]:
    """The topics, validated. A broken file means no library (Study still works), never a crash."""
    try:
        raw = json.loads((knowledge_dir / "library.json").read_text())["topics"]
    except Exception:  # noqa: BLE001 - the library is optional
        log.warning("library unavailable")
        return ()
    out = []
    for t in raw:
        if all(k in t for k in FIELDS) and t["evidence"] in EVIDENCE:
            entry = {k: t[k] for k in (*FIELDS, "aliases") if k in t}
            for k in OPTIONAL_FIELDS:
                if isinstance(t.get(k), str) and t[k].strip():
                    entry[k] = t[k].strip()
            out.append(entry)
    return tuple(out)


def public(knowledge_dir: Path) -> list[dict]:
    """What the browser shows: every field except the search aliases."""
    return [{k: t[k] for k in (*FIELDS, *OPTIONAL_FIELDS) if k in t} for t in load(knowledge_dir)]


# Study lessons for techniques Rien itself does not use (Analyse can still name them). The tutor may explain them; the chat's
# writer must never be handed them as research, or a lesson on how a pressure move works would become a recipe the writer
# could follow. engine_v2._playbook_for_writer passes for_writer=True. See DECISIONS, "Tactic parity".
SPOT_ONLY = frozenset({"minimizing", "forced_choice"})


def search(knowledge_dir: Path, query: str, n: int = 3, for_writer: bool = False) -> list[dict]:
    """The `n` topics (library topics and the tactics) that best match the words in `query`. Titles and aliases count
    most. Returns short reference notes: {id, title, note, evidence, sources}."""
    q = _words(query)
    if not q:
        return []
    scored: list[tuple[float, dict]] = []
    for t in load(knowledge_dir):
        if for_writer and t["id"] in SPOT_ONLY:
            continue
        head = _words(t["title"] + " " + " ".join(t.get("aliases", [])))
        body = _words(" ".join(str(t[k]) for k in ("summary", "example", "exploited", "spot")))
        s = 3 * len(q & head) + len(q & body)
        if s:
            scored.append((s, {"id": t["id"], "title": t["title"], "evidence": t["evidence"],
                               "note": f"{t['summary']} Example: {t['example']} How it is used: {t['exploited']} "
                                       f"How to notice it: {t['spot']}",
                               "sources": [s["source"] for s in t["sources"]]}))
    for k, text in TACTIC_EXPLANATIONS.items():
        if k == "SAFE_FALLBACK":
            continue
        head = _words(k.replace("_", " ") + " " + text.split(":", 1)[0] + " " + _TACTIC_ALIASES.get(k, ""))
        s = 3 * len(q & head) + len(q & _words(text))
        if s:
            scored.append((s, {"id": k, "title": text.split(":", 1)[0], "evidence": "strong", "note": text, "sources": []}))
    scored.sort(key=lambda x: -x[0])
    return [t for _, t in scored[:n]]
