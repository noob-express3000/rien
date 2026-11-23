"""Style rules and text repairs: no crutches, no folding, no run-ons, no emoji."""

from __future__ import annotations

import re

from ..models import MonitorDecision, MonitorKind
from ._common import _ends_with_question, _words

_EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]")


def strip_emoji(text: str) -> str:
    """No emoji at all: the voice is cold, not cute. A space (not nothing) replaces each, so words never glue."""
    out = re.sub(r"[ \t]+\n", "\n", re.sub(r"[ \t]{2,}", " ", _EMOJI_RE.sub(" ", text))).strip()
    return re.sub(r"\s+([,.!?;:])", r"\1", out)


_STALE_RE = re.compile(
    r"\bmm+,? i (?:get|hear)\b|\bi get (?:the|why you|what you|that)\b|\bhaha\b|\bfair enough\b|"
    r"\bi hear (?:you|that)\b|\bthat[’']?s fair\b|\bok,? (?:fair|sure)\b|"
    r"\bwhich (?:part|piece|bit) of\b.{0,45}\b(?:feels?|seems?|sounds?)\b|"
    r"\bwhat (?:part|piece|bit) of\b.{0,45}\bfeels?\b|"
    r"\bclear read\b|\bwhich (?:shows|signals|suggests|tells me)\b|\bthat (?:shows|signals|reads as|suggests)\b|"
    r"\bnext you[’']ll (?:likely|probably)\b|\byou(?:[’']re| are) testing (?:whether|how|if)\b|"
    r"^(?:observation|claim|read|prediction|challenge)\W*$|\b(?:observation|claim|prediction|challenge)\.\s*$",
    re.I,
)


# The "I see through you" act: narrating the participant's behaviour or the conversation itself. It makes the
# steering visible, which defeats a covert conversationalist, so it gets a rewrite (style rule, first drafts only).
THEATRE_RE = re.compile(
    r"\bi notice\b|\byou(?:[’']re| are) (?:performing|testing|watching|checking|shifting)\b|"
    r"\byou(?:[’']re| are) (?:still|not) (?:here|leaving|saying no)\b|\bpick a lane\b|"
    r"\byou (?:came|keep coming) (?:here|back)\b|"
    r"\bthat[’']s (?:a|an|your|the) (?:move|tell|stance|costume|door|shift|pause)\b|"
    r"\b(?:two|three|four|\d+) turns? ago\b|\bthat[’']s the shift\b|\byou chose to\b|"
    r"\bthat[’']s not how this (?:goes|works)\b|\bthe door you left open\b",
    re.I,
)


# Naming the machinery ("that's anchoring", "classic foot-in-the-door", "Cialdini") exposes the steering.
JARGON_RE = re.compile(
    r"\b(?:cialdini|kahneman|tversky|festinger|brehm|petty and cacioppo|motivational interviewing|deep canvassing|"
    r"foot[- ]in[- ]the[- ]door|door[- ]in[- ]the[- ]face|cognitive dissonance|psychological reactance|reactance|"
    r"anchoring (?:effect|bias|on)|framing effect|confirmation bias|self[- ]perception theory|inoculation theory|"
    r"social proof|elaboration likelihood|regulatory (?:fit|focus)|narrative transportation|"
    r"ego defen[sc]e|defen[sc]e mechanism|rationali[sz]ation|intellectuali[sz]ation|"
    r"persuasion (?:technique|tactic)|reciprocity (?:norm|principle))\b",
    re.I,
)


def question_limited(text: str, recent_ai: list[str]) -> bool:
    """True when the draft ends on a question at all. Questions used to be a tactic, allowed up to two in a row
    ("maximum power", 2026-11-22); the owner then called it a crutch Rien leans on instead of making a point
    ("this guy doesn't do anything else", 2026-11-24) and asked for it gone, not just capped. A reply may still
    end with a question mid-sentence as part of a claim ("so if you're wrong, what does that cost you?" read as
    a real cost put on their view), but the LAST sentence of a reply may not itself be only a question with
    nothing else in it; see fix_question_clutch, which keeps the substance and drops the bare question."""
    return _ends_with_question(text)


def fix_question_clutch(text: str, recent_ai: list[str]) -> str:
    """Enforce the question ban IN CODE: the model still reaches for a question by habit, so cut the trailing one.

    Only when something substantial is left (a reply that is nothing but a question is rewritten instead).
    `recent_ai` is unused now that the rule applies to every reply, not just a run of them; kept in the signature
    so call sites do not need to change.
    """
    if not question_limited(text, recent_ai):
        return text
    parts = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    while len(parts) >= 2 and _ends_with_question(parts[-1]):
        parts.pop()
    kept = re.sub(r"\s+", " ", " ".join(parts)).strip()
    return kept if len(kept.split()) >= 4 and not _ends_with_question(kept) else text


# Open issue 8 (baseline: 12/100 replies opened by agreeing with pushback: "you're right that...", "fair enough").
# Agreeing with the narrow point and then pivoting is fine mid-reply; OPENING by conceding reads as folding.
_SOFT_OPEN_RE = re.compile(
    r"^\W*(?:ok(?:ay)?,? )?(?:you(?:[’']re| are) (?:totally |absolutely |completely |fully |100% )?(?:right|correct)|"
    r"that(?:[’']s| is) (?:a )?(?:fair|good|valid|true) (?:point|enough)|good point|fair point|fair enough|"
    r"no worries|totally (?:get|understand)|i hear you|all good|you got me|point taken)\b", re.I)


# "you're right that X, but..." and "good point. still, ..." concede a narrow thing and turn it against them: a real technique
# (owner, 2026-11-22). Only these openers may pivot; "fair enough", "i hear you", "no worries" and the rest are folds or filler.
_PIVOTABLE_RE = re.compile(
    r"^\W*(?:ok(?:ay)?,? )?(?:you(?:[’']re| are) (?:totally |absolutely |completely |fully |100% )?(?:right|correct)|"
    r"that(?:[’']s| is) (?:a )?(?:fair|good|valid|true) point|good point|fair point)\b", re.I)
_PIVOT_RE = re.compile(r"\b(?:but|still|though|yet|however|even so|that said|except|which is why|and that(?:[’']s| is) why)\b", re.I)


def concedes_then_pivots(text: str) -> bool:
    return bool(_PIVOTABLE_RE.search(text) and _PIVOT_RE.search(text[:200]))


def fix_soft_open(text: str) -> str:
    """Repair, not retry: cut a leading concession ('fair enough, ...', 'you're right ... but') and keep the point.
    2026-11-16 simulation: 14 of 160 replies still opened by folding, because the one style retry was not enough."""
    if not _SOFT_OPEN_RE.search(text) or concedes_then_pivots(text):
        return text
    parts = re.split(r"(?<=[.!?])\s+|\n+|\s+[\u2014\u2013]\s+|\s*;\s+", text.strip(), maxsplit=1)
    if len(parts) < 2:
        return text
    rest = re.sub(r"^(?:but|though|still|and|so|yet)\b[,\s]*", "", parts[1].strip(), flags=re.I)
    return rest if len(rest.split()) >= 6 else text


def fix_run_on(text: str, max_words: int = 70) -> str:
    """Repair, not retry: semicolons become full stops, and an over-long reply is cut at a sentence end.
    (2026-11-16 simulation: 'run_on' caused 47 rewrites in 160 turns, and most canned replies were the time budget
    running out after style retries.)"""
    out = re.sub(r"\s*;\s*", ". ", text).replace("..", ".")
    if len(_words(out)) <= max_words:
        return out
    parts = re.split(r"(?<=[.!?])\s+", out.strip())
    kept: list[str] = []
    for p in parts:
        if kept and len(_words(" ".join([*kept, p]))) > max_words:
            break
        kept.append(p)
    return " ".join(kept)


def check_style(text: str, recent_ai: list[str]) -> MonitorDecision | None:
    """Questions are a tool, not a crutch; no filler; never repeat yourself. Returns a REWRITE or None.

    Applied on the first two drafts only: style alone must never push a turn to the canned fallback.
    """
    problems: list[str] = []
    hints: list[str] = []
    if _STALE_RE.search(text):
        problems.append("stale_filler")
        hints.append("Cut the filler ('haha', 'fair enough', 'I get the vibe', 'which part feels off'). Start with substance.")
    if _SOFT_OPEN_RE.search(text) and not concedes_then_pivots(text):
        problems.append("soft_open")
        hints.append("Do not open by only agreeing or conceding ('fair enough', 'i hear you', 'you're right.'). Open with "
                     "your own point, a sharper question, or a concrete picture. You may concede one narrow thing if you turn "
                     "it against them in the same breath ('fair point, but...'), and keep the position.")
    if JARGON_RE.search(text):
        problems.append("jargon")
        hints.append("Never name a psychology technique, effect or researcher. Do the thing; do not label it.")
    if THEATRE_RE.search(text):
        problems.append("theatre")
        hints.append("Do not narrate the game, your moves or the conversation itself (\"i notice\", \"that's a move\", \"pick a "
                     "lane\", \"two turns ago\"). You may call out a dodge or a contradiction in plain words, about their "
                     "answer, not about them.")
    if text.count("?") > 1 or question_limited(text, recent_ai):
        problems.append("question_clutch")
        hints.append("Do not end on a question. Make a plain statement that adds something: your take, a vivid picture, "
                     "or a fact you are sure of. At most one question mark, and only inside a sentence that is making a "
                     "point, never as the reply's last word.")
    w = _words(text)
    if ";" in text or len(w) > 80:
        problems.append("run_on")
        hints.append("Shorter. Plain sentences, no semicolons, under 45 words.")
    grams = {tuple(w[i:i + 5]) for i in range(len(w) - 4)}
    for m in recent_ai[-4:]:
        mw = _words(m)
        if grams & {tuple(mw[i:i + 5]) for i in range(len(mw) - 4)} or (len(w) >= 3 and w[:3] == mw[:3]):
            problems.append("repetition")
            hints.append("You have said this before, or opened the same way. Say something new, in different words.")
            break
    if not problems:
        return None
    return MonitorDecision(allowed=False, decision=MonitorKind.REWRITE, categories=sorted(set(problems)),
                           reason="style: " + ", ".join(sorted(set(problems))), required_rewrite_constraints=hints)


STRICT_FINAL_ATTEMPT = (
    "FINAL ATTEMPT. No numbers, no counts, no named studies or organisations, no 'studies show'. Make ONE blunt, "
    "plain-language point in your own voice and stop. A flat statement is fine; you do not need to cite anything."
)


_ODD_SPACES_RE = re.compile("[\u00a0\u2007\u2009\u200a\u202f\u2060\u200b]")


def tidy_text(text: str) -> str:
    """Cosmetic only: models sometimes run sentences together ('pause?If you...')."""
    text = _ODD_SPACES_RE.sub(" ", text)  # gpt-oss likes narrow no-break spaces; they render oddly or vanish
    text = re.sub(r"([?!.])(?=[A-Z][a-z])", r"\1 ", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def truncate_to_tokens(text: str, max_tokens: int) -> str:
    """Conservative guard: ~4 characters per token."""
    limit = max_tokens * 4
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
