"""The arcade: how unfair each game starts, and how persistence pays.

Owner design: the games are unfair by design but always winnable, and persistence (grit) must pay off. The AI cannot run per
frame, so it only sets the difficulty BETWEEN rounds: `director_params` reads what is already recorded about the participant
(how much they pushed back in the chat, how they did in earlier games) and returns numbers. Plain code, no model call. The
games run in the browser; each finished game is recorded as a GAME event and the reveal explains exactly how it cheated.
"""

from __future__ import annotations

GAMES = ("rps", "poker", "maze", "trail")

# what the reveal says each game did to you (the games themselves never explain their rules while you play)
HOW_IT_CHEATED = {
    "rps": "It peeked at your choice after you committed and countered it, with odds that started high and fell by a fixed "
           "step for every round you kept playing after a loss.",
    "poker": "It removed good cards from the deck before your draw, with odds that started high and fell by a fixed step "
             "for every hand you kept playing after a loss.",
    "maze": "It moved walls to close the corridor you were heading down, always leaving one route open, and shifted less "
            "often the longer you kept trying.",
    "trail": "It placed each obstacle where your own jumping rhythm would carry you into it, and its aim got worse for every "
             "attempt you made after falling.",
}

NAMES = {"rps": "Rock paper scissors", "poker": "Poker", "maze": "Maze", "trail": "Trail"}


def director_params(game: str, guard: float, earlier: list[dict]) -> dict:
    """Starting unfairness for a game, from the participant's guard level (0..1) and how earlier games went.

    A guarded participant gets a meaner start; someone who has already shown grit in an earlier game gets a slightly kinder one,
    because persistence is meant to pay. Always winnable: `cheat` falls by `decay` per round of grit and reaches zero.
    """
    if game not in GAMES:
        raise ValueError(game)
    guard = min(1.0, max(0.0, guard))
    cheat = 0.35 + 0.45 * guard
    grit_before = sum(int(g.get("retries_after_loss", 0)) for g in earlier)
    cheat = max(0.2, cheat - 0.01 * min(grit_before, 15))
    return {"game": game, "cheat": round(cheat, 2), "decay": 0.08, "rounds_to_win": {"rps": 5, "poker": 3}.get(game, 1),
            "shift_every": 6 if game == "maze" else None}
