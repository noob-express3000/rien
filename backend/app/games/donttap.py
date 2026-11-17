"""Don't tap: code only. Fake notifications and other baits tempt the player to touch the screen; no game model."""

from __future__ import annotations

from . import GameSpec

SPEC = GameSpec(
    id="donttap", name="Don't tap",
    how_it_cheated="It slid in fake notifications, a prize, a battery warning, a ringing call, a claim button and an error, with "
                   "extra well-timed baits early on, and fewer baits the longer the timer ran and the more rounds you kept "
                   "playing after a loss. Every bait was fake and any touch of the game area lost.")
