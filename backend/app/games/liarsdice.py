"""Liar's dice: the game model bids on the dice count or calls, from its own dice and the bids so far. Ones are not wild."""

from __future__ import annotations

import re

from . import GameSpec

_BID = re.compile(r"^(\d{1,2})x([1-6])$")
MAX_DICE = 10  # five each


def _int(v: object) -> int | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    return int(v) if isinstance(v, str) and v.strip().isdigit() else None


def _bid(token: object) -> tuple[int, int] | None:
    m = _BID.match(token) if isinstance(token, str) else None
    return (int(m.group(1)), int(m.group(2))) if m else None


def _raises(prev: tuple[int, int] | None, count: int, face: int) -> bool:
    return prev is None or count > prev[0] or (count == prev[0] and face > prev[1])


def clean(raw: dict, state: dict) -> dict:
    """Keep a well-formed raise (count 1..10, face 1..6) that beats the last bid, or a call when there is a bid to call."""
    none = {"call": False, "count": None, "face": None}
    hist = state.get("history") or []
    prev = _bid(hist[-1]) if hist else None
    total = (_int(state.get("wins")) or 0) + (_int(state.get("losses")) or 0)  # dice on the table, when the state says
    if raw.get("call") is True or (isinstance(raw.get("call"), str) and raw["call"].upper() in ("TRUE", "YES", "CALL")):
        return {**none, "call": True} if prev else none
    count, face = _int(raw.get("count")), _int(raw.get("face"))
    if count is None and face is None and _bid(raw.get("bid")):  # a "3x4" string is accepted too
        count, face = _bid(raw["bid"])  # type: ignore[misc]
    if count is None or face is None or not (1 <= count <= MAX_DICE and 1 <= face <= 6):
        return none
    if (total and count > total) or not _raises(prev, count, face):
        return none
    return {"call": False, "count": count, "face": face}


def fake(state: dict) -> dict:
    """Calls a bid that is above what its own dice and an even spread of the rest would make, else raises its commonest face."""
    hand = [int(d) for d in state.get("hand", []) if str(d).isdigit()]
    total = (state.get("wins") or 0) + (state.get("losses") or 0) or MAX_DICE
    unseen = max(0, total - len(hand))
    prev = _bid(state["history"][-1]) if state.get("history") else None
    best = max(range(1, 7), key=lambda f: (hand.count(f), f))
    if prev:
        count, face = (prev[0], best) if best > prev[1] else (prev[0] + 1, best)  # the smallest raise on its commonest face
        if prev[0] > hand.count(prev[1]) + unseen / 6 + 1 or count > total:
            return {"call": True, "line": "Count again."}
        return {"call": False, "count": count, "face": face}
    return {"call": False, "count": max(1, round(hand.count(best) + unseen / 6)), "face": best}


SPEC = GameSpec(
    id="liarsdice", name="Liar's dice", rounds_to_win=1, clean=clean, fake=fake,
    how_it_cheated="On some of its turns it looked at your dice before deciding whether to call your bid: it called a false bid "
                   "and never called a true one. The odds started high and fell by a fixed step for every call you kept "
                   "playing after a loss.")
