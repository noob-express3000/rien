"""Invite codes (owner, 2026-11-21: "Invite codes are probably better... at the end of the EULA").

A code is entered once, at the end of the agreement, and opens everything: the chat, Study and Analyse. Without one the server
makes no session that can reach a model. Codes never expire. Kinds:
- master: the owner's; no limits.
- pass: a tester's; reusable, with daily quotas per code (Settings.invite_quota), so a leaked code cannot drain the budget.
- once: the older one-time codes (`uses_left`); still honoured for a chat, never for anything else that is counted.
Only a peppered hash is stored (store.hash_code). Codes carry no names (owner choice).
"""

from __future__ import annotations

import re
import secrets

# No 0/O, 1/I/L: a code read aloud or copied from a phone survives. 31 symbols x 8 = about 40 bits; with the API throttle
# (1 request a second on /v1/access) guessing one is out of reach.
ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
KINDS = ("master", "pass")
COUNTED = ("chat", "tutor", "quiz", "analyse")


def new_code() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(8))
    return f"RIEN-{raw[:4]}-{raw[4:]}"


def canonical(code: str) -> str:
    """`rien 7kq3 m9xd`, `RIEN7KQ3M9XD` and `RIEN-7KQ3-M9XD` are the same code. Anything else (older codes) is used as typed."""
    s = code.strip()
    t = re.sub(r"[^A-Za-z0-9]", "", s).upper()
    if re.fullmatch(r"RIEN[A-Z0-9]{8}", t):
        return f"RIEN-{t[4:8]}-{t[8:]}"
    return s


QUOTA_MESSAGES = {
    "chat": "This invite code has started all of today's chats ({n}). It resets at midnight UTC.",
    "tutor": "This invite code has asked all of today's tutor questions ({n}). It resets at midnight UTC.",
    "quiz": "This invite code has played all of today's quiz rounds ({n}). It resets at midnight UTC.",
    "analyse": "This invite code has used today's Analyse allowance ({n} parts of 8,000 characters). It resets at midnight UTC.",
}
