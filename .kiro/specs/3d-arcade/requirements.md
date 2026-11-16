# Requirements — 3D Arcade

## Introduction

The arcade's MAZE and TRAIL become 3D (Three.js), keeping every rule of the flat versions: the director cheats, persistence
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
