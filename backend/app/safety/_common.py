"""Small helpers shared by the safety modules."""

from __future__ import annotations

import re

_FLAGS = re.IGNORECASE


_QUESTION_OPENER_RE = re.compile(
    r"^(?:what|why|how|when|where|who|which|is|are|do|does|did|can|could|would|should|will)\b", _FLAGS)


def _ends_with_question(text: str) -> bool:
    """A literal '?' always counts. A model sometimes drops the mark but keeps the interrogative shape (owner found
    this live, 2026-11-24: "what's the best thing you've actually caught because of one" with no '?' at all), so the
    last sentence is also checked for a question-word opener with no other end punctuation of its own."""
    clean = text.rstrip(" \t\n\"'”’)*_")
    if clean.endswith("?"):
        return True
    last = re.split(r"(?<=[.!])\s+|\n+", clean.strip())[-1].strip() if clean.strip() else ""
    return bool(last) and not last.endswith(".") and not last.endswith("!") and bool(_QUESTION_OPENER_RE.match(last))


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9’']+", text.lower())
