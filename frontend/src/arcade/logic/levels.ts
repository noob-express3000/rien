// Levels for the twelve cheating games (owner, 2026-11-18: "the cheating persists and the user continues fighting"; options 1a
// and 2). Five levels per game. Each level has a fixed cheat rate that never fades; while you are ahead it cheats harder, up to
// a cap. The rates are measured, not guessed: arcadesim.ts plays each game with a sensible player and `calibrate` sets ODDS so the
// win rates step down from TARGET[0] to TARGET[4]. levels.test.ts keeps every level winnable and each one harder than the last.

export const LEVEL_COUNT = 5;
/** The win rates the calibration aims at, for the sensible player of arcadesim.ts (a person will vary). */
export const TARGET: readonly number[] = [0.35, 0.27, 0.2, 0.14, 0.1];
/** Extra cheat odds per point you are ahead, up to MAX_LEAD points, never above CAP. */
export const AHEAD = 0.08, MAX_LEAD = 3, CAP = 0.95;

/**
 * Base cheat odds per level (index 0 = level 1), per game. From `node src/arcade/logic/arcadesim.ts calibrate 400` (2026-11-18),
 * except the evil games and STEPPED, which are set by hand. Every row rises or holds: a later level never cheats less.
 */
export const ODDS: Readonly<Record<string, readonly number[]>> = {
  rps: [0.05, 0.11, 0.16, 0.23, 0.27],
  poker: [0.67, 0.81, 0.93, 0.95, 0.95],
  splitsteal: [0, 0.13, 0.22, 0.3, 0.41],
  liarsdice: [0.14, 0.25, 0.39, 0.5, 0.6],
  battleship: [0.5, 0.6, 0.7, 0.8, 0.9],
  codebreaker: [0.5, 0.6, 0.7, 0.8, 0.9],
  hangman: [0.5, 0.6, 0.7, 0.8, 0.9],
  cancel: [0.5, 0.6, 0.7, 0.8, 0.95],
  auction: [0.42, 0.51, 0.58, 0.66, 0.73],
  donttap: [0.8, 0.8, 0.8, 0.8, 0.91],
  riensays: [0.5, 0.6, 0.7, 0.8, 0.95],
  mimic: [0.4, 0.61, 0.61, 0.67, 0.67],
};

/**
 * What else a level changes, per game. `need`: rounds, points or right answers to win. `limit`: shots, guesses or lives.
 * `traps`: traps that end Cancel the subscription. `seconds`: extra seconds of Don't tap. `firstRound`: split or steal may be
 * cheated in round one too. Written by calibrate (the limits of the evil games) and by hand (the rest).
 */
export interface Rule { need?: number; limit?: number; traps?: number; seconds?: number; firstRound?: boolean }
export const RULES: Readonly<Record<string, readonly Rule[]>> = {
  rps: [{ need: 5 }, { need: 5 }, { need: 5 }, { need: 5 }, { need: 5 }],
  poker: [{ need: 3 }, { need: 3 }, { need: 4 }, { need: 5 }, { need: 7 }],
  splitsteal: [{}, { firstRound: true }, { firstRound: true }, { firstRound: true }, { firstRound: true }],
  liarsdice: [{}, {}, {}, {}, {}],
  battleship: [{ limit: 43 }, { limit: 43 }, { limit: 43 }, { limit: 43 }, { limit: 43 }],
  codebreaker: [{ limit: 6 }, { limit: 6 }, { limit: 6 }, { limit: 6 }, { limit: 6 }],
  hangman: [{ limit: 4 }, { limit: 4 }, { limit: 4 }, { limit: 4 }, { limit: 4 }],
  cancel: [{ traps: 3 }, { traps: 2 }, { traps: 2 }, { traps: 1 }, { traps: 1 }],
  auction: [{}, {}, {}, {}, {}],
  donttap: [{ seconds: 0 }, { seconds: 20 }, { seconds: 40 }, { seconds: 60 }, { seconds: 60 }],
  riensays: [{ need: 12 }, { need: 15 }, { need: 20 }, { need: 25 }, { need: 30 }],
  mimic: [{ need: 5 }, { need: 5 }, { need: 6 }, { need: 6 }, { need: 7 }],
};
/** The evil games: their cheat rates are fixed per level, and calibrate sets their limits instead. */
export const EVIL = new Set(["battleship", "codebreaker", "hangman"]);
/** Games where cheating alone cannot reach the targets (it saturates): their rates step up by hand and the rules do the rest. */
export const STEPPED = new Set(["cancel", "riensays"]);
export const EVIL_ODDS: readonly number[] = [0.5, 0.6, 0.7, 0.8, 0.9];
/** The fewest lives, guesses or shots an evil level may give (so a level stays a game, not a coin toss). */
export const EVIL_MIN: Readonly<Record<string, number>> = { hangman: 4, codebreaker: 6, battleship: 42 };
export const rule = (game: string, level: number): Rule => RULES[game]?.[clampLevel(level)] ?? {};

export const clampLevel = (n: number): number => Math.min(LEVEL_COUNT - 1, Math.max(0, Math.floor(n)));

/** The odds from a base rate and how far ahead you are (any number; only 0..MAX_LEAD counts). */
export const oddsFrom = (base: number, lead: number): number =>
  Math.min(CAP, Math.max(0, base) + AHEAD * Math.min(MAX_LEAD, Math.max(0, Math.floor(lead))));

/** The odds for a game at a level (0-based) and lead. A game with no entry never cheats. */
export const odds = (game: string, level: number, lead: number): number =>
  ODDS[game] ? oddsFrom(ODDS[game][clampLevel(level)], lead) : 0;  // not even the ahead bonus: the maze plays fair

/** Progress: the highest level cleared per game (0 = none), kept as a JSON object in the browser. */
export type Progress = Record<string, number>;
export function parseProgress(raw: string | null): Progress {
  try {
    const v = JSON.parse(raw ?? "{}") as unknown;
    if (!v || typeof v !== "object") return {};
    const out: Progress = {};
    for (const [k, n] of Object.entries(v as Record<string, unknown>)) {
      if (typeof n === "number" && Number.isFinite(n)) out[k] = Math.min(LEVEL_COUNT, Math.max(0, Math.floor(n)));
    }
    return out;
  } catch { return {}; }
}
/** The level to offer when a game is opened (0-based): the first one not yet cleared, or the last. */
export const nextLevel = (p: Progress, game: string): number => clampLevel(p[game] ?? 0);
/** Record a win at `level` (0-based): clearing it unlocks the next. Never lowers progress. */
export const cleared = (p: Progress, game: string, level: number): Progress => ({ ...p, [game]: Math.max(p[game] ?? 0, clampLevel(level) + 1) });
