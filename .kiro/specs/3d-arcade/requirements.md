> **Superseded (2026-11-19).** The arcade was removed at the owner's request, so this spec no longer describes the code. It is kept as a record; see `DECISIONS.md` ("Final batch").

# Requirements — 3D Arcade

> **Superseded in part (2026-11-18):** the maze's shards, locked exit and the director's targeted wall shifts were replaced by the hunted maze. See `.kiro/specs/hunted-maze/`.


## Introduction

The arcade's MAZE becomes 3D (Three.js); TRAIL was built in 3D and later cut by the owner (2026-11-17), keeping every rule of the flat versions: the director cheats, persistence
wears it down, and each game stays winnable. The flat versions remain as the fallback.

Global constraints (apply to every requirement):
- No new model calls and no new server endpoints. Games run in the browser; results use the existing game-result event.
- The consent text, Exit, refusal and distress behaviour are unchanged. Exit stays visible.
- The 3D code is loaded only when a 3D game opens. The first page load must not grow.
- No symbol glyphs the retro font lacks (they render as empty boxes). Text and drawn shapes only.

---

### Requirement 1 — First-person maze

**User story:** As a participant, I want to walk the maze in first person, so that the shifting walls feel threatening.

1. WHEN the maze starts and 3D is available THE SYSTEM SHALL render it as a first-person view with fog and a flashlight.
2. THE SYSTEM SHALL move the player one cell per step and turn in quarter turns, from keys (arrows, WASD), on-screen buttons and swipes.
3. WHEN the director shifts the walls THE SYSTEM SHALL animate the change and SHALL NEVER seal every route to the exit.
4. EVERY maze SHALL be solvable from the start, and from any cell the player can reach after any number of shifts.
5. THE exit cell, the player's cell and the outer border SHALL never become walls.

### Requirement 2 — 3D trail

1. WHEN the trail starts and 3D is available THE SYSTEM SHALL render the runner and obstacles in a corridor seen from behind.
2. THE game rules (jump physics, collision window, rhythm-reading obstacles, speed ramp, goal) SHALL be identical to the flat trail, because both
   renderers draw the same game state.

### Requirement 3 — Fallbacks and comfort

1. IF WebGL is unavailable, OR the person has turned motion off (the MOTION switch or the system setting), THE SYSTEM SHALL play the flat version.
2. IF the graphics context is lost mid-game THE SYSTEM SHALL say so and restart that game flat.
3. THE 3D renderers SHALL release their GPU resources when the player leaves the game.
4. NOTHING SHALL flash faster than three times a second; the flashlight flicker is slow and small.

### Requirement 4 — Tested logic

1. THE maze rules in Requirement 1.3 to 1.5 SHALL live in one pure module with property-based tests (fast-check) that run
   for arbitrary maze sizes, seeds and shift sequences.
2. THE browser script SHALL start both games and report whether 3D or the fallback ran.

### Requirement 5 — Full-screen maze with levels (added 2026-11-17)

1. THE maze SHALL fill the screen, with its score, map and controls floating over the view, and a back button instead of the top bar.
2. A run SHALL be three levels of growing size. Each level has 2, 3, then 4 shards on dead ends; the exit stays locked (red) until all
   are collected.
3. NO wall shift SHALL cut the player off from the exit or from any shard still needed, or wall in a shard (property-tested).
4. THE player SHALL have footprints, three pings per level (light the next stretch of the route to the nearest thing still needed),
   a map that grows on tap, hold-to-walk buttons, keys and swipes.
