"""Evil code-breaker (Mastermind): code only. Rien switches its secret code to one that fits every earlier clue."""

from __future__ import annotations

from . import GameSpec

SPEC = GameSpec(
    id="codebreaker", name="Code-breaker",
    how_it_cheated="It changed its secret code after your guesses, always to a code that matched every clue it had already shown "
                   "you, choosing the one whose answer to your latest guess told you the least. It did it more often at each "
                   "level, and more as your guesses got closer.")
