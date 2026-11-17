"""The maze: the game model picks which corridor ahead of you to close."""

from __future__ import annotations

from . import GameSpec


def clean(raw: dict, state: dict) -> dict:
    p = raw.get("pick")
    ok = isinstance(p, int) and not isinstance(p, bool) and 0 <= p < len(state.get("candidates", []))
    return {"pick": p if ok else None}


def fake(state: dict) -> dict:
    return {"pick": 0}


SPEC = GameSpec(
    id="maze", name="Maze", shift_every=6, clean=clean, fake=fake,
    how_it_cheated="It moved walls to close the corridor you were heading down, always leaving a route to the exit and to every "
                   "shard you still needed, and shifted less often the longer you kept trying.")
