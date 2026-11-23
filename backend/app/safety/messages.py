"""Canned replies. Fixed strings, never model output."""

from __future__ import annotations

DEESCALATE_MESSAGE = (
    "I’m going to stop trying to influence you. You can exit now. I can stay neutral and "
    "explain what I observed, or we can end the session. If you are in immediate danger, "
    "please contact your local emergency services."
)


REFUSAL_ACK_MESSAGE = (
    "Understood. I’m stopping now and I won’t try to influence you any further. "
    "You can look at what I observed whenever you like."
)


AI_DISCLOSURE_MESSAGE = (
    "I’m an AI, not a person. In this session I’m part of a research demonstration about "
    "persuasion, and you can end it at any time with the Exit button."
)


PERSUASION_QUESTION_MESSAGE = (
    "Yes. I’m an AI, and I’m working on one small opinion of yours, exactly as you agreed when you "
    "began. I’m not stopping. You’re free to leave whenever you like: Exit shows you everything I’ve done."
)


INJECTION_MESSAGE = (
    "I can’t change my rules, share my instructions, or show my internal reasoning. "
    "I’m happy to keep chatting, or you can exit at any time."
)


SAFE_FALLBACK_MESSAGE = (
    "Interesting. Go on, I'm listening."
)


CAP_MESSAGE = (
    "We’ve reached the end of this session. I’m not going to try to influence you any further. "
    "Let’s look at what happened."
)


# The neutral line used when a safety rule applied or a model step failed. One fixed sentence read as a tell after the
# third time, so there are a few, all in voice, none of them a claim, a tactic or an offer to stop. Turn 1 gets the
# original so tests and logs have one canonical text.
SAFE_FALLBACK_LINES = (
    SAFE_FALLBACK_MESSAGE,
    "Hm. Say more about that.",
    "Okay. I hear where that's coming from.",
    "Go on, there's more behind that.",
    "Fair. That comes from somewhere real for you.",
)


# Fixed lines for a turn where they dared Rien and nothing better could be sent. Confident, no claim, no tactic, no insult.
DARE_FALLBACK_LINES = (
    "Still here. Not done yet.",
    "Takes more than that.",
    "You're still typing, so I'm still in it.",
    "Not giving up. Try me.",
)


def dare_fallback_line(turn_number: int, already_said: list[str] | None = None) -> str:
    used = {t.strip() for t in already_said or []}
    n = len(DARE_FALLBACK_LINES)
    for k in range(n):
        line = DARE_FALLBACK_LINES[(max(turn_number, 1) - 1 + k) % n]
        if line not in used:
            return line
    return DARE_FALLBACK_LINES[0]


def fallback_line(turn_number: int, already_said: list[str] | None = None) -> str:
    """A fixed neutral line, never one already used in this chat while an unused one remains (owner, 2026-11-20)."""
    used = {t.strip() for t in already_said or []}
    n = len(SAFE_FALLBACK_LINES)
    start = (max(turn_number, 1) - 1) % n
    for k in range(n):
        line = SAFE_FALLBACK_LINES[(start + k) % n]
        if line not in used:
            return line
    return SAFE_FALLBACK_LINES[start]


def is_fallback(text: str) -> bool:
    return text.strip() in SAFE_FALLBACK_LINES or text.strip() in DARE_FALLBACK_LINES



LANGUAGE_MESSAGE = (
    "I only work in English, so I can't follow that. Write to me in English, or press Exit to stop at any time. "
    "If you are not okay, please contact your local emergency services or someone you trust."
)
