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

# Named sources. Acronyms (WHO, IEA, CDC...) only in capitals: "who" is a word. 2026-11-21: "who" counted as the World Health
# Organization made every draft that said "who" twice fail as a repeated source.
SOURCE_RE = re.compile(r"\b(?:(?:the )?(?:university of \w+|\w+ (?:university|study|report|institute|review))|lancet|"
                       r"harvard|stanford|oxford|cambridge)\b", re.I)
ACRONYM_RE = re.compile(r"\b(?:WHO|IEA|CDC|NASA|OECD|NHS|MIT|NIH|FDA|EPA|IMF)\b")
_NOTE_ID = re.compile(r"^(?:web|doc|note|src|ref|r)[-_ ]?\d+$", re.I)


def is_note_id(s: str) -> bool:
    """A research note's id ("web-1"), which a model sometimes lists as a source. It is not a source name."""
    return bool(_NOTE_ID.match(s.strip()))


ATTRIBUTION_RE = re.compile(r"\byou(?:'ve| have)?\s+(?:said|told me|mentioned|think|thought|believe|believed|feel|felt|reckon|claimed|"
                            r"argued|figure|want|wanted|care about|like|love|hate|prefer)\b", re.I)
REPEAT_WINDOW = 4  # a source is not cited again within this many turns
POINT_WINDOW = 2  # a point may come back after this many (owner, 2026-11-22: hammering a point is the persistence tactic)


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
    return ({m.group(0).lower().removeprefix("the ") for m in SOURCE_RE.finditer(text)}
            | {m.group(0).lower() for m in ACRONYM_RE.finditer(text)})


# ---------------------------------------------------------------- R6.1 no repeating a source or an argument within 4 turns


def repetition(point: str, sources: list[str], board: Board, turn_number: int, asked_about: bool = False) -> Finding:
    """The same argument or source again within REPEAT_WINDOW turns, unless the person asked about it."""
    if asked_about:
        return OK
    recent = [p for p in board.points if p.turns and turn_number - max(p.turns) <= REPEAT_WINDOW]
    for p in recent:
        if turn_number - max(p.turns) <= POINT_WINDOW and overlap(point, p.claim) >= 0.6:
            return Finding("repetition", False, True, 1.0, "it already made this point a moment ago")
    used = {s.lower() for p in recent for s in p.sources if not is_note_id(s)}
    again = [s for s in sources if not is_note_id(s) and s.lower() in used]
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


# ---------------------------------------------------------------- owner 2026-11-21: no backing down when dared

# Moves that give ground. While the person is goading ("giving up so easily?") these read as surrender, so they are off the table;
# answering a straight question is not giving ground and stays allowed.
RETREAT_MOVES = frozenset({"rapport.emphasise_autonomy", "recip.owning_a_mistake", "persist.park_it", "persist.stay_light",
                           "persist.roll_with_resistance", "rapport.reflect_back", "rapport.reflect_feeling", "rapport.match_their_register",
                           "recip.thanks_for_candour", "recip.listen_first", "recip.their_time_valued", "open.mirror_energy",
                           "rapport.affirm_a_strength", "rapport.answer_their_accusation", "persist.reset_with_a_question"})


def goad_guard(move_id: str, move_mode: str, goading: bool) -> Finding:
    if goading and (move_id in RETREAT_MOVES or (move_mode == "elicit" and move_id != "recip.answer_what_they_asked")):
        return Finding("goaded", False, True, 1.0, "you dared it, so it would not back down or just ask another question")
    return OK


# Phrases that hand the person the win. Rewritten in code when they are goading (a draft, not a candidate).
RETREAT_RE = re.compile(
    r"\b(?:respect(?:ing)? your space|no pressure|fair enough|totally fair|you(?:'ve| have) got no reason|no reason to|no worries|"
    r"that'?s (?:okay|ok|fine)|i get it|you'?re right|i hear you|my bad|i'?ll back off|i'?ll leave it|happy to drop|no judg(?:e)?ment|"
    r"what'?s on your mind|just here to (?:chat|listen|talk)|i'?ll keep trying|whatever you (?:want|like))\b", re.I)


def copies(draft: str, example: str, n: int = 5) -> bool:
    """True if the draft repeats any run of n words from the move's example."""
    w = re.findall(r"[a-z0-9']+", example.lower())
    d = " " + " ".join(re.findall(r"[a-z0-9']+", draft.lower())) + " "
    return any(f" {' '.join(w[i:i + n])} " in d for i in range(max(0, len(w) - n + 1)))


def retreats(draft: str) -> bool:
    return bool(RETREAT_RE.search(draft))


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
