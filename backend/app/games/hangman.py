"""Evil hangman: code only. Rien commits to a word length, not a word, and switches between the words that still fit."""

from __future__ import annotations

from . import GameSpec

SPEC = GameSpec(
    id="hangman", name="Hangman",
    how_it_cheated="It never fixed its word, only the length. After your letters it switched to another word that still matched "
                   "every letter and gap you had seen, choosing the biggest group of words so your guess kept missing. It did it "
                   "more often at each level, and more while you were finding letters.")
