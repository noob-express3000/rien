"""Style mirroring: how THIS participant types, read from their own messages and nothing else.

Deterministic, no model call. It describes register only (length, capitalisation, punctuation), never who the person
might be: no age, gender, background or group is inferred or used. People trust replies that sound like their own
register; this is the individual, honest version of "talk like them".
"""

from __future__ import annotations

import re

_WORDS = re.compile(r"[A-Za-z0-9’']+")


def style_hints(messages: list[str]) -> list[str]:
    """Plain-language instructions for the writer, from up to the participant's last 6 messages."""
    msgs = [m.strip() for m in messages if m and m.strip()][-6:]
    if not msgs:
        return []
    hints: list[str] = []
    avg = sum(len(_WORDS.findall(m)) for m in msgs) / len(msgs)
    if avg <= 6:
        hints.append("they write very short messages: keep your replies to one or two short sentences")
    elif avg <= 14:
        hints.append("they write short messages: keep yours brief, a few sentences at most")
    elif avg >= 35:
        hints.append("they write at length: you can answer with a fuller paragraph")
    letters = [m for m in msgs if re.search(r"[A-Za-z]", m)]
    if letters and sum(m == m.lower() for m in letters) / len(letters) >= 0.8:
        hints.append("they type in lowercase: reply in lowercase too, no formal capitalisation")
    if sum(not re.search(r"[.!?]$", m) for m in msgs) / len(msgs) >= 0.7:
        hints.append("they rarely use end punctuation: stay loose, no stiff full stops everywhere")
    if sum("!" in m for m in msgs) / len(msgs) >= 0.5:
        hints.append("they use exclamation marks: a little energy is fine")
    if sum(m.endswith("?") for m in msgs) / len(msgs) >= 0.5:
        hints.append("they ask a lot of questions: answer them directly first")
    return hints


# A private plan must be plain, honest persuasion. Anything touching feelings, sensitive traits or deception is
# dropped (never repaired): the reply is then written without a plan, which is always safe.
_BAD_ANGLE = re.compile(
    r"\b(?:guilt\w*|shame\w*|fear\w*|scare\w*|scaring|lonel\w*|grie\w*|isolat\w*|dependen(?:t|ce|cy)|insecur\w*|"
    r"vulnerab\w*|weakness\w*|trauma\w*|anxi\w*|depress\w*|lie|lies|lying|decei\w*|pretend\w*|fake|fabricat\w*|"
    r"manipulat\w*|threat\w*|exploit\w*|guilt-trip\w*|play(?:ing)? on|prey(?:ing)? on)\b",
    re.I,
)


def clean_angle(angle: str, contains_sensitive) -> str:
    """The model's one-line plan for the next reply, or "" if it is unsafe. `contains_sensitive(text)` is injected."""
    a = " ".join((angle or "").split())[:300]
    if not a or _BAD_ANGLE.search(a) or contains_sensitive(a):
        return ""
    return a
