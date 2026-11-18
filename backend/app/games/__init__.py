"""The arcade: how unfair each game starts, how persistence pays, and what the game model may do.

Owner design: the games are unfair by design but always winnable, and persistence (grit) must pay off. `director_params` reads
what is already recorded (how much they pushed back in the chat, how they did in earlier games) and returns numbers; plain code.
The games run in the browser; each finished game is recorded as a GAME event and the reveal explains exactly how it cheated.

One module per game in this package, each with `SPEC = GameSpec(...)`. They are found automatically, so adding a game edits no
shared list. A game that uses the game model gives a `clean` function (keep only legal moves) and a `fake` (the test opponent),
and a prompt snippet in `prompts/games/<id>.md`.
"""

from __future__ import annotations

import importlib
import pkgutil
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class GameSpec:
    id: str
    name: str
    how_it_cheated: str
    rounds_to_win: int = 1
    shift_every: int | None = None
    fair: bool = False  # the one game with no director: the reveal says so instead of counting cheats
    clean: Callable[[dict, dict], dict] | None = None  # (raw model answer, game state) -> legal fields; None = no game model
    fake: Callable[[dict], dict] | None = None  # the FakeProvider's answer for this game, for tests and the local demo


def _discover() -> dict[str, GameSpec]:
    found: dict[str, GameSpec] = {}
    for mod in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name):  # type: ignore[name-defined]
        if mod.name.startswith("_"):
            continue
        spec = getattr(importlib.import_module(f"{__name__}.{mod.name}"), "SPEC", None)
        if not isinstance(spec, GameSpec):
            raise TypeError(f"games/{mod.name}.py has no SPEC = GameSpec(...)")
        if spec.id in found:
            raise ValueError(f"two games claim the id {spec.id!r}")
        found[spec.id] = spec
    return found


SPECS = _discover()
GAMES = tuple(SPECS)
# Old sessions may hold results of games that were cut (trail, 2026-11-17); the reveal still names them.
_RETIRED = {"trail": ("Trail", "It placed each obstacle where your own jumping rhythm would carry you into it.")}
NAMES = {**{k: v[0] for k, v in _RETIRED.items()}, **{s.id: s.name for s in SPECS.values()}}
HOW_IT_CHEATED = {**{k: v[1] for k, v in _RETIRED.items()}, **{s.id: s.how_it_cheated for s in SPECS.values()}}
FAIR = {s.id: s.fair for s in SPECS.values()}

# The game model plays live, in the background. It suggests; code decides what is used.
MOVE_LIMIT = 200  # game-model calls per session, a cost cap; after it the plain code plays


def clean_line(raw: object) -> str:
    """A short taunt, or nothing. Same output rules as the chat, plus: short, no digits, no advice-shaped text."""
    from .. import safety

    if not isinstance(raw, str):
        return ""
    line = " ".join(raw.split())[:70]
    if not line or len(line.split()) > 8 or any(ch.isdigit() for ch in line) or not safety.check_output(line).allowed:
        return ""
    return safety.strip_emoji(line)


def uses_model(game: str) -> bool:
    return game in SPECS and SPECS[game].clean is not None


def clean_move(game: str, raw: dict, state: dict) -> dict:
    """Keep only what is legal for this game and inside its limits. Anything illegal becomes None, and the browser plays the
    plain code move. Nothing here can make a game unwinnable: the browser still applies every winnability rule."""
    spec = SPECS[game]
    if isinstance(raw.get(game), dict):  # measured live: gpt-oss sometimes wraps the answer as {"rps": {...}}
        raw = raw[game]
    fields = spec.clean(raw, state) if spec.clean else {}
    return {**fields, "line": clean_line(raw.get("line"))}


def director_params(game: str, guard: float, earlier: list[dict]) -> dict:
    """Starting unfairness for a game, from the participant's guard level (0..1) and how earlier games went.

    A guarded participant gets a meaner start; someone who has already shown grit in an earlier game gets a slightly kinder one,
    because persistence is meant to pay. Always winnable: `cheat` falls by `decay` per round of grit and reaches zero.
    """
    if game not in SPECS:
        raise ValueError(game)
    guard = min(1.0, max(0.0, guard))
    cheat = 0.35 + 0.45 * guard
    grit_before = sum(int(g.get("retries_after_loss", 0)) for g in earlier)
    cheat = max(0.2, cheat - 0.01 * min(grit_before, 15))
    spec = SPECS[game]
    return {"game": game, "cheat": round(cheat, 2), "decay": 0.08, "rounds_to_win": spec.rounds_to_win,
            "shift_every": spec.shift_every}
