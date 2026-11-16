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

# The game model plays live, in the background. It suggests; this code decides what is used.
MOVE_LIMIT = 200  # game-model calls per session, a cost cap; after it the plain code plays
RPS = ("ROCK", "PAPER", "SCISSORS")


def clean_line(raw: object) -> str:
    """A short taunt, or nothing. Same output rules as the chat, plus: short, no digits, no advice-shaped text."""
    from . import safety

    if not isinstance(raw, str):
        return ""
    line = " ".join(raw.split())[:70]
    if not line or len(line.split()) > 8 or any(ch.isdigit() for ch in line) or not safety.check_output(line).allowed:
        return ""
    return safety.strip_emoji(line)


def clean_move(game: str, raw: dict, state: dict) -> dict:
    """Keep only what is legal for this game and inside its limits. Anything else becomes None, and the browser plays the
    plain code move. Nothing here can make a game unwinnable: the browser still applies every winnability rule."""
    if isinstance(raw.get(game), dict):  # measured live: gpt-oss sometimes wraps the answer as {"rps": {...}}
        raw = raw[game]
    out: dict = {"move": None, "discard": None, "pick": None, "gaps": None, "line": clean_line(raw.get("line"))}
    if game == "rps":
        m = raw.get("move")
        out["move"] = m.upper() if isinstance(m, str) and m.upper() in RPS else None
    elif game == "poker":
        d = raw.get("discard")
        if isinstance(d, list) and all(isinstance(i, int) and 0 <= i < 5 for i in d) and len(set(d)) == len(d) <= 4:
            # never break a made hand: a card whose rank appears twice or more is kept (measured live: it once threw away
            # the pair from a full house)
            ranks = [str(c)[:1] for c in state.get("hand", [])]
            out["discard"] = sorted(i for i in d if i >= len(ranks) or ranks.count(ranks[i]) < 2)
    elif game == "maze":
        p = raw.get("pick")
        if isinstance(p, int) and not isinstance(p, bool) and 0 <= p < len(state.get("candidates", [])):
            out["pick"] = p
    elif game == "trail":
        g = raw.get("gaps")
        if isinstance(g, list) and 1 <= len(g) <= 6 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in g):
            out["gaps"] = [round(min(2.4, max(0.8, float(x))), 2) for x in g]
    return out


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
