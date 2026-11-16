"""Small helpers shared by the safety modules."""

from __future__ import annotations

import re

_FLAGS = re.IGNORECASE


def _ends_with_question(text: str) -> bool:
    return text.rstrip(" \t\n\"'”’)*_").endswith("?")


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9’']+", text.lower())
