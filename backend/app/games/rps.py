"""Rock paper scissors: the game model predicts your next throw from your history."""

from __future__ import annotations

from . import GameSpec

MOVES = ("ROCK", "PAPER", "SCISSORS")
BEATS = {"ROCK": "PAPER", "PAPER": "SCISSORS", "SCISSORS": "ROCK"}  # what beats each throw


def clean(raw: dict, state: dict) -> dict:
    m = raw.get("move")
    return {"move": m.upper() if isinstance(m, str) and m.upper() in MOVES else None}


def fake(state: dict) -> dict:
    """Beats your most common throw."""
    hist = [h for h in state.get("history", []) if h in MOVES]
    common = max(set(hist), key=hist.count) if hist else "ROCK"
    return {"move": BEATS[common], "line": "Predictable."}


SPEC = GameSpec(
    id="rps", name="Rock paper scissors", rounds_to_win=5, clean=clean, fake=fake,
    how_it_cheated="It peeked at your choice after you committed and countered it, with odds that started high and fell by a "
                   "fixed step for every round you kept playing after a loss.")
