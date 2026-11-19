"""Evil battleship: code only. Rien re-places its unsunk ships, never against a clue it has already shown."""

from __future__ import annotations

from . import GameSpec

SPEC = GameSpec(
    id="battleship", name="Battleship",
    how_it_cheated="It moved its unsunk ships after your shots, always to places that matched every hit, miss and sunk ship you "
                   "had already seen, so a shot that would have hit often landed in water instead. It did it more often at each "
                   "level, and more with every ship you sank.")
