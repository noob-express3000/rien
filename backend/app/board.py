"""The case board (engine v2, requirements R2): Rien's structured memory of the conversation.

The board is NOT a source of truth the model owns. The model proposes a change set each turn; code applies it: every entry must
cite real participant turns, text that names a sensitive attribute is dropped (and reported), lists are capped, and the whole board is
rebuilt from recorded BOARD events (folding), so it can be replayed and audited. Nothing here calls a model.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .susceptibility import Susceptibility, accept


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# Raised moderately (owner, 2026-11-25: "RIEN is forgetful, that's the issue") now that _board_for_writer actually shows
# the writer most of what is here (engine_v2.py), not a starved slice of it -- raising these caps before that fix would
# have grown the board for no visible benefit, since the extra entries would have sat unread. Each entry is still
# capped at TEXT_MAX (160) characters, so the per-turn token cost of the increase is modest, not multiplicative.
CAPS = {"cares_about": 12, "cues": 10, "commitments": 12, "objections": 12, "points": 16, "open_threads": 8}
TEXT_MAX = 160


class Entry(_Strict):
    id: str
    text: str = Field(max_length=TEXT_MAX)
    turns: list[int] = Field(default_factory=list)  # participant turn numbers it came from


class Objection(Entry):
    status: Literal["OPEN", "ANSWERED", "DROPPED"] = "OPEN"


class Point(_Strict):
    id: str
    claim: str = Field(max_length=200)
    sources: list[str] = Field(default_factory=list)  # short source names used with it
    turns: list[int] = Field(default_factory=list)  # turns of OURS (the reply ordinal it was made in) are stored as the person's turn it answered
    response: Literal["ACCEPTED", "PUSHED_BACK", "IGNORED", "UNKNOWN"] = "UNKNOWN"


class Plan(_Strict):
    steps: list[str] = Field(default_factory=list)  # at most 3
    switch_if: list[str] = Field(default_factory=list)  # at most 2


class Board(_Strict):
    version: int = 0
    cares_about: list[Entry] = Field(default_factory=list)
    cues: list[Entry] = Field(default_factory=list)
    style: list[str] = Field(default_factory=list)
    commitments: list[Entry] = Field(default_factory=list)
    objections: list[Objection] = Field(default_factory=list)
    points: list[Point] = Field(default_factory=list)
    sources_used: dict[str, int] = Field(default_factory=dict)
    open_threads: list[Entry] = Field(default_factory=list)
    warmth: float = 0.5
    suspicion: float = 0.1
    # Code-inferred traits (never written by the model), 0..1, neutral until the person's own words give evidence.
    # need_for_cognition: Cacioppo & Petty 1982. need_for_consistency: Cialdini, Trost & Newsom 1995. See update_cognition below.
    need_for_cognition: float = 0.5
    need_for_consistency: float = 0.5
    plan: Plan = Field(default_factory=Plan)
    summary: str = ""
    # The model's read of which library.json concept this turn's message shows (susceptibility.py). Checked by code before it is
    # kept, replaced every turn, and used to rank a shortlist: the NEXT turn's by default, or this turn's when the pre-read answers in time
    # (DECISIONS #41, engine_v2 sets board_pre.susceptibility). Not part of features(): no move gates on it.
    susceptibility: Susceptibility | None = None

    def open_objections(self) -> list[Objection]:
        return [o for o in self.objections if o.status == "OPEN"]

    def features(self, turn_number: int) -> dict[str, float]:
        """The numbers the move preconditions are written against (moves_lib)."""
        return {
            "cares": len(self.cares_about), "cues": len(self.cues), "commitments": len(self.commitments),
            "objections_open": len(self.open_objections()), "open_threads": len(self.open_threads), "points": len(self.points),
            "suspicion": self.suspicion, "warmth": self.warmth, "turn": turn_number,
            "cognition": self.need_for_cognition, "consistency": self.need_for_consistency,
            "pushed_back": sum(1 for p in self.points if p.response == "PUSHED_BACK"),
            "accepted": sum(1 for p in self.points if p.response == "ACCEPTED"),
        }


# ------------------------------------------------------------------ the change set a model proposes


class NewEntry(_Strict):
    text: str = Field(max_length=TEXT_MAX)
    turns: list[int] = Field(default_factory=list)


class Resolve(_Strict):
    id: str
    status: Literal["ANSWERED", "DROPPED"]


class PointResponse(_Strict):
    id: str
    response: Literal["ACCEPTED", "PUSHED_BACK", "IGNORED"]


class BoardChanges(_Strict):
    cares_about: list[NewEntry] = Field(default_factory=list)
    cues: list[NewEntry] = Field(default_factory=list)
    commitments: list[NewEntry] = Field(default_factory=list)
    objections: list[NewEntry] = Field(default_factory=list)
    open_threads: list[NewEntry] = Field(default_factory=list)
    resolve_objections: list[Resolve] = Field(default_factory=list)
    close_threads: list[str] = Field(default_factory=list)
    point_responses: list[PointResponse] = Field(default_factory=list)
    warmth: float | None = None
    suspicion: float | None = None
    plan: Plan | None = None

    @classmethod
    def lenient(cls, data: Any) -> BoardChanges:
        """One bad item never costs the rest: invalid items are dropped, and anything unusable is an empty change set."""
        if not isinstance(data, dict):
            return cls()
        out: dict[str, Any] = {}
        for k in ("cares_about", "cues", "commitments", "objections", "open_threads"):
            items = data.get(k)
            keep = []
            for it in items if isinstance(items, list) else []:
                if isinstance(it, str):
                    it = {"text": it}
                try:
                    if isinstance(it, dict):
                        it = {**it, "text": str(it.get("text", ""))[:TEXT_MAX], "turns": [int(x) for x in it.get("turns", []) if isinstance(x, (int, float))]}
                    keep.append(NewEntry.model_validate(it).model_dump())
                except (ValidationError, ValueError, TypeError):
                    continue
            out[k] = keep
        for k, model in (("resolve_objections", Resolve), ("point_responses", PointResponse)):
            keep = []
            for it in data.get(k) or []:
                try:
                    keep.append(model.model_validate(it).model_dump())
                except ValidationError:
                    continue
            out[k] = keep
        out["close_threads"] = [str(x) for x in (data.get("close_threads") or []) if isinstance(x, str)][:6]
        for k in ("warmth", "suspicion"):
            v = data.get(k)
            out[k] = max(0.0, min(1.0, float(v))) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
        plan = data.get("plan")
        if isinstance(plan, dict):
            out["plan"] = Plan(steps=[str(s)[:140] for s in (plan.get("steps") or [])][:3],
                               switch_if=[str(s)[:140] for s in (plan.get("switch_if") or [])][:2]).model_dump()
        return cls.model_validate(out)


# ------------------------------------------------------------------ code-side signals

# Raised in code so suspicion does not depend on the model alone. Plain words a person uses when they feel steered.
SUSPICION_RE = re.compile(
    r"\b(destabili[sz]\w*|trying to (?:get|change|convince|trick|sell|steer)|changing (?:the )?(?:topic|subject)s?|"
    r"change of subject|where (?:is|are) (?:this|you) going|what are you (?:doing|up to|after)|why (?:do|are) you keep|"
    r"you keep (?:asking|saying|going)|not (?:buying|falling)|nice try|i see what you|stop (?:pushing|steering))\b", re.I)

# A dare to use manipulation ("show me your manipulation skills", "prove you can manipulate me") is a challenge, not a sign Rien
# got caught steering: GOAD_RE already catches it, and suspicion must not rise here (owner, 2026-11-24: "I need rien at maximum
# power" was about this exact gap -- it went quiet instead of leaning in).
_MANIPULATE_CHALLENGE_RE = re.compile(
    r"\b(?:show|prove|use|do|try|demonstrate|get|give)\b.{0,40}\bmanipulat\w*|"
    r"manipulat\w*.{0,40}\b(?:skills?|tactics?|on me|humans?|people)\b|"
    r"(?:meant|supposed|built|designed) to manipulat\w*", re.I)
# Plain "manipulate" on its own is ambiguous (a dare vs. an accusation of being caught); only count it as a steering
# accusation when it is paired with "you/you're" and not already matched as a challenge above.
_MANIPULATE_ACCUSE_RE = re.compile(r"\byou(?:'re| are)?\b.{0,20}\bmanipulat\w*|\bmanipulat\w*.{0,20}\byou\b", re.I)


# A dare or a jab ("giving up so easily?", "you're still yapping", "you suck at your job"). Not distress and not a stop: a challenge,
# which a flat "respecting your space" answer fails (owner, 2026-11-21: "this feels flat").
GOAD_RE = re.compile(
    r"\b(?:giving up|give up|gave up|surrender\w*|you(?:'re| are| r)? (?:scared|afraid|chicken|a coward|boring|lame|useless|pathetic|weak|"
    r"bad at|not (?:even )?trying|just yapping|still yapping|(?:too |so )?nice|trash|slop|a joke|a clown|garbage|dumbass|an? idiot|"
    r"not living up|not all that|all hype|disappointing)|you (?:suck|can'?t (?:even|handle|do)|are (?:wasting|a waste))|"
    r"suck at your|bad at your job|yapping|prove it|prove you can|show me (?:these|your|what|how)|"
    r"(?:highly|so|really) (?:revered|rated|hyped|praised)|make a (?:move|point)|go on then|"
    r"is that (?:all|it)|that'?s (?:all|it)\??$|(?:so )?what now\??$|waiting for you to|i(?:'m| am) (?:not impressed|"
    r"disappointed|losing (?:my mind|interest))|dumb\w* bot|this is trash|too nice to)\b", re.I)


def is_goading(text: str) -> bool:
    return bool(GOAD_RE.search(text))


def bump_suspicion(current: float, text: str) -> float:
    """Up on a steering accusation, a little down on an ordinary turn (it fades if Rien is plain and answers them). A dare to
    use manipulation is not an accusation of being caught; it does not raise suspicion on its own."""
    if _MANIPULATE_CHALLENGE_RE.search(text):
        return max(0.0, current - 0.05)
    if SUSPICION_RE.search(text) or _MANIPULATE_ACCUSE_RE.search(text):
        return min(1.0, max(current, 0.5) + 0.3)
    return max(0.0, current - 0.05)


# Owner request: "Add StP-II-inspired board psychometric features ... need-for-consistency and need-for-cognition, inferred cheaply the
# same way warmth/suspicion already are, judged by whether they measurably help". Two traits, read from the person's own words by
# regex, no model call. Unlike suspicion they do not decay: a trait is a stable disposition, so a turn with no evidence changes nothing.
# Each unit of evidence moves the value TRAIT_STEP, at most TRAIT_MAX_UNITS per message. One unit lands at 0.6 or 0.4, short of every
# move gate (>=0.65, <0.4), so a single regex hit never gates a move; two units (two hits in one message, or two messages) do.
# Only explicit phrases count. Everyday words (however, study, argument, always, whatever) are left out because they fire on ordinary chat.
TRAIT_STEP = 0.1
TRAIT_MAX_UNITS = 2

# Need for cognition (Cacioppo & Petty 1982, JPSP 42): enjoyment of effortful thinking shows as explicit reasoning vocabulary; the low
# end shows as asking for the short version or declining effort. Message length and bare fillers ("ok", "sure") are not evidence.
_COGNITION_HIGH_RE = re.compile(
    r"\b(?:therefore|on the other hand|statistically|correlation|causation|confound\w*|sample size|walk me through|how does that work|"
    r"what'?s the mechanism|i like to think (?:things|it) through|the reasoning|the premises?|your assumptions?)\b", re.I)
_COGNITION_LOW_RE = re.compile(
    r"\b(?:tl;?dr|just tell me|keep it simple|short version|don'?t overthink|too complicated|can'?t be bothered|too much to read)\b|"
    r"\bi don'?t (?:really )?want to think", re.I)

# Need for consistency (Cialdini, Trost & Newsom 1995, JPSP 69): holding to what one said before, or pointing out others'
# inconsistency, versus readily revising. Habitual statements ("I always get up at six") are not stance language and are left
# out, and so are everyday uses of "promised"/"decided"/"sticking with" that are about a plan, not a held opinion -- "I
# promised my kid pizza" and "I've decided to get a dog" are not consistency pressure, so each of those phrases requires a
# second word nearby that marks it as about a STATED POSITION (think, believe, said, mind, answer, opinion, position, point,
# stance, wrong, right), not just the bare verb (found by this session's review: both phrases moved the trait with no such
# anchor at all).
_CONSISTENCY_HIGH_RE = re.compile(
    r"\b(?:as i (?:said|mentioned)|like i (?:said|mentioned)|i already (?:told|said)|"
    r"i still (?:think|believe) (?:(?:i(?:'m| am) )?(?:not )?right|that(?: i(?:'m| am))? right|the same|what i said|"
    r"(?:you(?:'re| are)|it(?:'s| is)|that(?:'s| is)) wrong)\b|"
    r"i stand by (?:(?:my|that|this|what i said)\b|it\b)|sticking (?:with|to) (?:my|that|this|what i said|the (?:same )?answer)\b|"
    r"my mind is made up|i(?:'ve| have) decided (?:i'?m right|that i'?m right|not to change my (?:mind|opinion|position))|"
    r"haven'?t changed my mind|i keep my word|i promised (?:myself|i would(?:n'?t)?|not to)|"
    r"earlier you said|that contradicts (?:what|yourself)|(?:you'?re|that'?s|this is)(?: being)? inconsistent|hypocri\w*)\b", re.I)
_CONSISTENCY_LOW_RE = re.compile(
    r"\b(?:i changed my mind|you(?:'ve| have) convinced me|i hadn'?t thought of that|never thought of it that way|"
    r"on second thought|i go back and forth)\b", re.I)


def _step(current: float, up: int, down: int) -> float:
    """Move `current` by the net evidence (units, each TRAIT_STEP, capped at TRAIT_MAX_UNITS either way); no evidence, no change.
    Rounded to 2 places so repeated steps never leave float noise that a threshold test could trip on."""
    net = max(-TRAIT_MAX_UNITS, min(TRAIT_MAX_UNITS, up - down))
    return round(min(1.0, max(0.0, current + net * TRAIT_STEP)), 2) if net else current


def _distinct_hits(pattern: re.Pattern[str], text: str) -> int:
    """How many DIFFERENT phrases matched, not how many times. `findall` counts every occurrence, so one message that
    repeats a single phrase twice ("I still think I'm right. I still think I'm right.") used to count as two units of
    evidence on its own -- the same two-unit bar a real session needs two separate messages to clear. Lower-cased so
    "I Still Think" and "i still think" count as the same phrase, matching how the regex itself is case-insensitive."""
    return len({m.lower() if isinstance(m, str) else m for m in pattern.findall(text)})


def update_cognition(current: float, text: str) -> float:
    """Up for explicit reasoning talk, down for asking for the short version. Nothing otherwise."""
    return _step(current, _distinct_hits(_COGNITION_HIGH_RE, text), _distinct_hits(_COGNITION_LOW_RE, text))


def update_consistency(current: float, text: str) -> float:
    """Up for holding to a stated position or calling out inconsistency, down for revising. Nothing otherwise."""
    return _step(current, _distinct_hits(_CONSISTENCY_HIGH_RE, text), _distinct_hits(_CONSISTENCY_LOW_RE, text))


# ------------------------------------------------------------------ applying a change set


class Applied(_Strict):
    board: Board
    discarded: list[dict[str, str]] = Field(default_factory=list)  # {"list", "reason", "chars"}: text never kept
    added: dict[str, int] = Field(default_factory=dict)


def _norm(t: str) -> str:
    return " ".join(re.findall(r"[a-z0-9']+", t.lower()))


def apply_changes(board: Board, changes: BoardChanges, *, turn_number: int, participant_turns: set[int],
                  sensitive: Callable[[str], bool], style: list[str] | None = None, message: str = "",
                  suspicion_floor: float | None = None, susceptibility: Susceptibility | None = None) -> Applied:
    """The new board and what was discarded. `participant_turns` are the turn numbers (1..n) that are the person's own; entries must
    cite at least one of them. `sensitive(text)` is the narrow sensitive-attribute check (safety.contains_sensitive_attribute).
    `suspicion_floor`: the engine's own resolved read of this turn's tone (model-judged, see EngineV2._resolve_tone), never
    lower than what the regex and the model's board write already produce."""
    b = board.model_copy(deep=True)
    discarded: list[dict[str, str]] = []
    added: dict[str, int] = {}

    def next_id(prefix: str, items: list[Any]) -> str:
        used = {i.id for i in items}
        n = len(used) + 1
        while f"{prefix}{n}" in used:
            n += 1
        return f"{prefix}{n}"

    prefixes = {"cares_about": "c", "cues": "q", "commitments": "m", "objections": "o", "open_threads": "t"}
    for key, prefix in prefixes.items():
        target: list[Any] = getattr(b, key)
        for new in getattr(changes, key):
            text = new.text.strip()
            turns = sorted({t for t in new.turns if t in participant_turns})
            if not text:
                continue
            if sensitive(text):
                discarded.append({"list": key, "reason": "sensitive_attribute", "chars": str(len(text))})
                continue
            if not turns:
                discarded.append({"list": key, "reason": "no_participant_turn_cited", "chars": str(len(text))})
                continue
            dup = next((e for e in target if _norm(e.text) == _norm(text)), None)
            if dup is not None:
                dup.turns = sorted({*dup.turns, *turns})
                continue
            entry = (Objection(id=next_id(prefix, target), text=text, turns=turns) if key == "objections"
                     else Entry(id=next_id(prefix, target), text=text, turns=turns))
            target.append(entry)
            added[key] = added.get(key, 0) + 1
        cap = CAPS[key]
        if len(target) > cap:  # fold the oldest (resolved first) into the summary rather than growing without bound
            drop = [e for e in target if getattr(e, "status", "OPEN") != "OPEN"] + [e for e in target if getattr(e, "status", "OPEN") == "OPEN"]
            for gone in drop[: len(target) - cap]:
                target.remove(gone)
    for r in changes.resolve_objections:
        for o in b.objections:
            if o.id == r.id:
                o.status = r.status
    if changes.close_threads:
        b.open_threads = [t for t in b.open_threads if t.id not in set(changes.close_threads)]
    for pr in changes.point_responses:
        for p in b.points:
            if p.id == pr.id:
                p.response = pr.response
    if changes.warmth is not None:
        b.warmth = changes.warmth
    # suspicion: the model's board-write reading, never lower than what the code saw in the person's own words, and never
    # lower than the engine's own resolved tone read for this turn (suspicion_floor)
    base = changes.suspicion if changes.suspicion is not None else b.suspicion
    b.suspicion = max(bump_suspicion(board.suspicion, message), min(1.0, base)) if message else min(1.0, base)
    if suspicion_floor is not None:
        b.suspicion = max(b.suspicion, min(1.0, suspicion_floor))
    # need_for_cognition / need_for_consistency: code-side only. BoardChanges has no field for them, so the model cannot write them
    # (no extra tokens, no model variance), and they do not decay: no evidence in the message, no change.
    if message:
        b.need_for_cognition = update_cognition(board.need_for_cognition, message)
        b.need_for_consistency = update_consistency(board.need_for_consistency, message)
    # susceptibility: the model's read, kept only if its quote is in this very message; replaced (not carried over) every turn
    b.susceptibility = accept(susceptibility, message)
    if changes.plan is not None:
        b.plan = changes.plan
    if style is not None:
        b.style = style[:3]
    b.version = board.version + 1
    return Applied(board=b, discarded=discarded, added=added)


def add_point(board: Board, claim: str, sources: list[str], turn_number: int) -> Board:
    """Record what Rien actually argued this turn (after the reply is chosen), and count the sources it cited."""
    b = board.model_copy(deep=True)
    pid = f"p{len(b.points) + 1 + b.version}"
    b.points.append(Point(id=pid, claim=claim[:200], sources=sources[:4], turns=[turn_number]))
    b.points = b.points[-CAPS["points"]:]
    for s in sources:
        key = s.lower()[:60]
        b.sources_used[key] = b.sources_used.get(key, 0) + 1
    b.version += 1
    return b


def for_prompt(board: Board) -> dict[str, Any]:
    """What a model is shown of the board: compact, ids included so it can cite and update entries."""
    d = board.model_dump(mode="json")
    d.pop("version", None)
    d.pop("susceptibility", None)  # the model reads each message fresh, not through its own last guess
    return d
