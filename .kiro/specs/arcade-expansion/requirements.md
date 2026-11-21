> **Superseded (2026-11-19).** The arcade was removed at the owner's request, so this spec no longer describes the code. It is kept as a record; see `DECISIONS.md` ("Final batch").

# Requirements — Arcade expansion

> **Superseded in part (2026-11-18):** the Seven Rooms campaign (Requirement 4), the director's cut and hard mode were removed; the hunted maze replaces them and now unlocks the themes. See `.kiro/specs/hunted-maze/`.
>
> **Superseded in part (2026-11-18):** "always winnable, persistence pays" (the odds fading with grit) was replaced by five levels with cheating that never fades, measured winnable per level; see `frontend/src/arcade/logic/levels.ts` and DECISIONS.md.


## Introduction

The arcade grows from 3 games to 13 and gains a campaign ("The Seven Rooms"). Owner, 2026-11-17: "It's an arcade."

Global constraints (every requirement):
- The arcade needs no agreement. So no game may persuade the player about anything outside the game, or profile them beyond
  their moves in the game. Parodying a trick (dark patterns, sunk cost) is allowed and is the point of the odd games.
- The game model sees game state only, never the chat. Code decides what is legal; the model only suggests.
- Unfair by design, always winnable: the director's odds fall with persistence, and an "evil" game stays consistent with every
  clue it has given (it may change its secret, never lie about the past).
- No invented facts. No symbol glyphs the retro font lacks (draw shapes instead). Nothing flashes faster than 3 times a second.
- One layout for all games (score top, stage middle, controls at the bottom), no borders where spacing will do, phone first.

### Requirement 1 — A kit, one file per game, found automatically
1. Each game SHALL be one frontend module in `frontend/src/arcade/games/` and one backend module in `backend/app/games/`, found
   automatically, so adding a game edits no shared list.
2. A game that uses the game model SHALL add a prompt snippet `prompts/games/<id>.md` and a `clean` function that keeps only legal moves.
3. Pure game logic (the cheating algorithms, scoring, legality) SHALL live in `frontend/src/arcade/logic/` with property tests.

### Requirement 2 — Turn-based games
1. **Split or steal**: repeated rounds; both pick SPLIT or STEAL in secret; the game model predicts the player and picks when to betray.
2. **Liar's dice**: hidden dice, bids and calls; the game model bids and calls bluffs.
3. **Evil battleship**: the player shoots Rien's fleet; Rien moves ships to dodge, consistent with every hit and miss shown.
4. **Evil code-breaker**: guess a 4-colour code; Rien switches to any code that still matches every clue given.
5. **Evil hangman**: Rien changes its word to dodge guesses, consistent with every letter shown.

### Requirement 3 — Odd games
1. **Cancel the subscription**: escape a fake subscription through named dark patterns; the end screen names each one used.
2. **Dollar auction**: bid against Rien for 100 points where both bids are paid; the game model escalates; walking away early wins.
3. **Don't tap**: hold still while Rien baits with fake notifications; within the motion limits.
4. **Rien says**: Simon says with tricky wording.
5. **Mimic chests**: pick one of three; the game model learns which side you favour and moves the mimic there.

### Requirement 4 — The Seven Rooms campaign
1. Seven rooms in order, each one game, each opened by one line from Rien. Losing never ends the run: you retry the room.
2. Between rooms, a case file of how you play, from your moves only.
3. A final room that opens with Rien reading your case file back to you (what it learned, from your play only).
4. Unlocks: CRT colour themes, a director's cut (how it cheated, per room), and a hard mode. Progress is kept in the browser.
