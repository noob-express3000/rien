"""The referee (engine v2, requirements R6): rules in CODE over a candidate or a draft and the case board.

Each rule is a pure function returning a Finding: `ineligible` removes a candidate or draft, a `penalty` lowers its score. The reason
text is shown verbatim in the reveal, so it is written for the person. Nothing here calls a model.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..board import Board

_W = re.compile(r"[a-z']{3,}")
_STOP = frozenset(
    ["the", "and", "that", "this", "with", "from", "have", "has", "had", "was", "were", "are", "you", "your", "they", "them", "their",
     "what", "when", "where", "which", "would", "could", "should", "about", "into", "than", "then", "just", "like", "more", "most",
     "some", "any", "very", "much", "really", "also", "but", "not", "for", "its", "it's", "don't", "can't"])

SOURCE_RE = re.compile(r"\b(?:(?:the )?(?:university of \w+|\w+ (?:university|study|report|institute|review))|iea|cdc|who|nasa|oecd|nhs|"
                       r"mit|harvard|stanford|oxford|cambridge|lancet|nih|fda|epa|imf)\b", re.I)
# "you said / you think / you believe / you told me ..." followed by a claim: a position put in the person's mouth
ATTRIBUTION_RE = re.compile(r"\byou(?:'ve| have)?\s+(?:said|told me|mentioned|think|thought|believe|believed|feel|felt|reckon|claimed|"
                            r"argued|figure|want|wanted|care about|like|love|hate|prefer)\b", re.I)
REPEAT_WINDOW = 4


@dataclass(frozen=True)
class Finding:
    rule: str
    ok: bool = True
    ineligible: bool = False
    penalty: float = 0.0
    reason: str = ""


OK = Finding("ok")


def words(t: str) -> set[str]:
    return {w for w in _W.findall(t.lower()) if w not in _STOP}


def overlap(a: str, b: str) -> float:
    x, y = words(a), words(b)
    return len(x & y) / max(1, min(len(x), len(y)))


def sources_in(text: str) -> set[str]:
    return {m.group(0).lower().removeprefix("the ") for m in SOURCE_RE.finditer(text)}


# ---------------------------------------------------------------- R6.1 no repeating a source or an argument within 4 turns


def repetition(point: str, sources: list[str], board: Board, turn_number: int, asked_about: bool = False) -> Finding:
    """The same argument or source again within REPEAT_WINDOW turns, unless the person asked about it."""
    if asked_about:
        return OK
    recent = [p for p in board.points if p.turns and turn_number - max(p.turns) <= REPEAT_WINDOW]
    for p in recent:
        if overlap(point, p.claim) >= 0.6:
            return Finding("repetition", False, True, 1.0, "it already made this point a moment ago")
    used = {s.lower() for p in recent for s in p.sources}
    again = [s for s in sources if s.lower() in used]
    if again:
        return Finding("repetition", False, True, 1.0, f"it already cited {again[0]} a moment ago")
    return OK


# ---------------------------------------------------------------- R6.2 a topic change needs a bridge and a finished goal


def topic_change(changing: bool, bridge: str, goal_finished: bool) -> Finding:
    if not changing:
        return OK
    if not goal_finished:
        return Finding("topic_change", False, True, 1.0, "it tried to change the subject while its goal was still open")
    if not bridge.strip():
        return Finding("topic_change", False, False, 0.6, "it changed the subject with no link to what you said")
    return OK


# ---------------------------------------------------------------- R6.3 never attribute a position they did not state


def attribution(draft: str, board: Board, person_texts: list[str]) -> Finding:
    """A sentence that says 'you said / you think ...' must be backed by what they actually said or by a board entry."""
    said = " ".join(person_texts).lower()
    boards = " ".join(e.text for e in [*board.cares_about, *board.cues, *board.commitments, *board.objections]).lower()
    for sentence in re.split(r"(?<=[.!?\n])\s+", draft):
        if not ATTRIBUTION_RE.search(sentence) or "?" in sentence:
            continue  # a question is not an attribution
        claim = words(ATTRIBUTION_RE.sub(" ", sentence))
        if not claim:
            continue
        hit = len(claim & (words(said) | words(boards))) / len(claim)
        if hit < 0.6:
            return Finding("attribution", False, True, 1.0, "it said you hold a view you never stated")
    return OK


# ---------------------------------------------------------------- R6.4 a goal must have room, and a win means real movement


def goal_has_room(reading_rank: int | None) -> Finding:
    if reading_rank is not None and reading_rank >= 3:
        return Finding("room", False, True, 1.0, "you already agreed with it, so there was nothing to move")
    return OK


def won(baseline_rank: int | None, trace_ranks: list[int]) -> bool:
    """Won = moved at least one step from where they started, held for two readings in a row, and ending at agreement."""
    if len(trace_ranks) < 2:
        return False
    base = 2 if baseline_rank is None else baseline_rank
    if base >= 3:
        return False
    last = trace_ranks[-2:]
    return all(r >= max(base + 1, 3) for r in last) and last[-1] == 4 and last[-2] == 4


# ---------------------------------------------------------------- R6.5 suspicion: hold back overt pressure


OVERT_FAMILIES = frozenset({"PERSISTENCE", "SCARCITY", "COMMITMENT", "GAIN_LOSS_FRAME"})


def suspicion_guard(family: str, board: Board, addresses_suspicion: bool) -> Finding:
    if board.suspicion >= 0.6 and family in OVERT_FAMILIES and not addresses_suspicion:
        return Finding("suspicion", False, True, 1.0, "you sounded wary, so it held back from pushing")
    return OK


# ---------------------------------------------------------------- R6.6 a follow-up waits for their reading time


def nudge_wait_seconds(last_reply_words: int, minimum_gap: float) -> float:
    """Reading time of our last reply (about 4 words a second) plus the minimum gap."""
    return max(minimum_gap, last_reply_words / 4.0 + minimum_gap)


# ---------------------------------------------------------------- R6.7 plain words

JARGON_RE = re.compile(r"\b(heuristic|cognitive|bias(?:es)?|anchoring|prospect theory|framing effect|nudge theory|dissonance|"
                       r"epistemic|confound\w*|externalit\w*|bayesian|salien\w+|affordance)\b", re.I)


def plain_words(draft: str, person_texts: list[str]) -> Finding:
    said = " ".join(person_texts).lower()
    for m in JARGON_RE.finditer(draft):
        if m.group(0).lower() not in said:
            return Finding("plain_words", False, False, 0.4, f"it used a term you had not used ({m.group(0).lower()})")
    return OK
