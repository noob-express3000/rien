"""The hunted maze: the one game that does not cheat. Code only (no game model); the hunters run in the browser and are
property-tested there for fairness (frontend/src/arcade/logic/hunt.test.ts)."""

from __future__ import annotations

from . import GameSpec

SPEC = GameSpec(
    id="maze", name="Maze", fair=True,
    how_it_cheated="It did not cheat. The walls moved on a timer and showed which cells would change first, and the hunters "
                   "knew only what they could see along a corridor, what they heard, and what they told each other.")
