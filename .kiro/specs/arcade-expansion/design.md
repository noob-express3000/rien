# Design — Arcade expansion

## Frontend

```
src/arcade/kit.ts        Run (score, director line, cheat odds, grit), Opponent (asks the game model ahead), layout helpers
src/arcade/index.ts      finds games/*.ts with import.meta.glob; gameView(id); the arcade home; the campaign hook
src/arcade/games/<id>.ts export const GAME: GameDef
src/arcade/logic/<x>.ts  pure rules, property-tested with fast-check (`npm test`)
src/arcade/campaign.ts   The Seven Rooms
```

```ts
interface GameDef {
  id: string; title: string; goal: string;      // goal: one short line on the start card
  group: "games" | "odd"; order: number;        // where it sits on the arcade home
  tweak?(p: GameParams): void;                  // harder or easier than the server's baseline
  start(run: Run): void | Promise<void>;        // draw with run.play(hud, stage, controls); finish with run.end(won, msg)
}
```

`Run` gives every game: `run.p` (odds from the server), `run.cheats()`, `run.round(won)`, `run.pips(n)`, `run.say(line)`,
`run.hud`, `run.play(hud, stage, controls?)`, `run.end(won, message)` (records the result and shows Again / back, or the
campaign's next room), `run.habit(text)` (a line for the campaign's case file, about play only), `run.opponent()` (an
Opponent for this game), `run.calm()` (reduced motion).

## Backend

```
backend/app/games/__init__.py  finds the game modules; GAMES, NAMES, HOW_IT_CHEATED, director_params, clean_move, clean_line
backend/app/games/<id>.py      SPEC = GameSpec(...)
prompts/game-player.md         the shared rules; prompts/games/<id>.md adds one game's fields
```

```py
@dataclass(frozen=True)
class GameSpec:
    id: str; name: str; how_it_cheated: str
    rounds_to_win: int = 1; shift_every: int | None = None
    clean: Callable[[dict, dict], dict] | None = None   # None = the game does not use the game model
    fake: Callable[[dict], dict] | None = None          # the FakeProvider's move, for tests and the local demo
```

The game-model state stays `GameMoveIn` (history, hand, candidates, recent, wins, losses): every new game fits those fields
(for example liar's dice bids go in `history` as "3x4", its dice in `hand`).

## Testing
- Backend: one test module per game for `clean` (legal moves only), plus the shared tests run over every discovered game.
- Frontend: property tests for every evil algorithm (consistency with every clue shown, always winnable).
- e2e: every game opens from the arcade home, starts, takes input, and returns; the campaign runs room 1 to room 2.
