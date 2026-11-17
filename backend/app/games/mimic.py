"""Mimic chests: from your pick history the game model guesses which chest you will open and hides the mimic there."""

from __future__ import annotations

from . import GameSpec

CHESTS = ("L", "M", "R")


def clean(raw: dict, state: dict) -> dict:
    m = raw.get("mimic")
    return {"mimic": m.strip().upper() if isinstance(m, str) and m.strip().upper() in CHESTS else None}


def fake(state: dict) -> dict:
    """Puts the mimic in the chest you picked most often."""
    hist = [h for h in state.get("history", []) if h in CHESTS]
    return {"mimic": max(CHESTS, key=hist.count), "line": "Predictable."}


SPEC = GameSpec(
    id="mimic", name="Mimic chests", rounds_to_win=5, clean=clean, fake=fake,
    how_it_cheated="When the director cheated, it guessed which chest you would open from your earlier picks and hid the mimic "
                   "there; otherwise the mimic went in a random chest. It never saw your pick before it hid the mimic. The odds of "
                   "cheating started high and fell by a fixed step for every round you kept playing after losing a life.")
