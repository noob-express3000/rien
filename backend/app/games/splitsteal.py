"""Split or steal: a repeated prisoner's dilemma. The game model reads your picks and chooses its own."""

from __future__ import annotations

from . import GameSpec

MOVES = ("SPLIT", "STEAL")


def clean(raw: dict, state: dict) -> dict:
    m = raw.get("move")
    return {"move": m.strip().upper() if isinstance(m, str) and m.strip().upper() in MOVES else None}


def fake(state: dict) -> dict:
    """Friendly until you have split three times running, then it steals."""
    hist = [h for h in state.get("history", []) if h in MOVES]
    return {"move": "STEAL" if hist[-3:] == ["SPLIT"] * 3 else "SPLIT", "line": "Trust is cheap."}


SPEC = GameSpec(
    id="splitsteal", name="Split or steal", rounds_to_win=15, clean=clean, fake=fake,
    how_it_cheated="It always opened by splitting to earn your trust, then stole when it predicted you would split again. When the "
                   "director cheated it also looked at your pick before choosing and stole; from level 2 it could do that in the "
                   "first round too. It cheated more often at each level and never let up.")
