"""Five-card draw: the game model chooses its own discards."""

from __future__ import annotations

from . import GameSpec


def clean(raw: dict, state: dict) -> dict:
    d = raw.get("discard")
    if not (isinstance(d, list) and all(isinstance(i, int) and not isinstance(i, bool) and 0 <= i < 5 for i in d)
            and len(set(d)) == len(d) <= 4):
        return {"discard": None}
    # never break a made hand: a card whose rank appears twice or more is kept (measured live: it once threw away the pair
    # from a full house)
    ranks = [str(c)[:1] for c in state.get("hand", [])]
    return {"discard": sorted(i for i in d if i >= len(ranks) or ranks.count(ranks[i]) < 2)}


def fake(state: dict) -> dict:
    """Throws away every card below ten."""
    return {"discard": [i for i, c in enumerate(state.get("hand", [])) if c[:1] in "23456789"][:4]}


SPEC = GameSpec(
    id="poker", name="Poker", rounds_to_win=3, clean=clean, fake=fake,
    how_it_cheated="It removed good cards from the deck before your draw, with odds that started high and fell by a fixed "
                   "step for every hand you kept playing after a loss.")
