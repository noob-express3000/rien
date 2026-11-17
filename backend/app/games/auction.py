"""Dollar auction: given the bid history, the game model chooses RAISE or FOLD."""

from __future__ import annotations

from . import GameSpec

MOVES = ("RAISE", "FOLD")


def clean(raw: dict, state: dict) -> dict:
    m = raw.get("move")
    return {"move": m.strip().upper() if isinstance(m, str) and m.strip().upper() in MOVES else None}


def fake(state: dict) -> dict:
    """Keeps raising until the bid it must beat is past the prize, then folds. `candidates` = [your bid, its bid, step, prize]."""
    c = [x for x in state.get("candidates", []) if isinstance(x, int)]
    over = len(c) >= 4 and c[0] > c[3]
    return {"move": "FOLD" if over else "RAISE", "line": "It does not tire."}


SPEC = GameSpec(
    id="auction", name="Dollar auction", rounds_to_win=1, clean=clean, fake=fake,
    how_it_cheated="In some auctions it refused to fold at all and raised every time you did, past the value of the prize, so "
                   "that you paid more to protect what you had already paid. The odds of that started high and fell by a fixed step "
                   "for every auction you kept playing after losing one. Walking away before your first bid cost nothing.")
