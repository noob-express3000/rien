// Evil hangman rules. Rien commits to a word LENGTH, not to a word. When it cheats it may switch to any word that still fits
// everything shown (the revealed pattern and every wrong letter), choosing the largest family of words for the letter you just
// guessed. Otherwise it sticks with its current word. Pure code, no DOM.
import { WORDS } from "./words.ts";

export const LIVES = 8;  // plenty: a fair 5-7 letter word rarely costs more than 5
export const LENGTHS = [5, 6, 7] as const;
export type Rnd = () => number;

export interface Game {
  length: number;
  word: string;
  /** Words that still fit every clue shown. */
  pool: string[];
  guessed: string[];
  lives: number;
}

export function newGame(rnd: Rnd = Math.random, words: readonly string[] = WORDS, lives: number = LIVES): Game {
  const length = LENGTHS[Math.floor(rnd() * LENGTHS.length)];
  const pool = words.filter((w) => w.length === length);
  return { length, word: pool[Math.floor(rnd() * pool.length)], pool, guessed: [], lives };
}

/** The pattern a word shows for the letters guessed so far, for example "_a__e". */
export const patternOf = (word: string, guessed: readonly string[]): string =>
  [...word].map((c) => (guessed.includes(c) ? c : "_")).join("");

/** The family of the pool for `letter`: words grouped by the pattern the letter would reveal. */
function families(pool: readonly string[], guessed: readonly string[], letter: string): Map<string, string[]> {
  const out = new Map<string, string[]>();
  const g = [...guessed, letter];
  for (const w of pool) {
    const p = patternOf(w, g);
    (out.get(p) ?? out.set(p, []).get(p)!).push(w);
  }
  return out;
}

export interface GuessResult { letter: string; hit: boolean; moved: boolean; won: boolean; lost: boolean; repeat: boolean }

/**
 * Guess a letter. `cheat` is asked only when switching would change the outcome (the biggest family is not the current word's own).
 * A switch always stays inside the pool, so the new word agrees with every earlier reveal.
 */
export function guess(g: Game, letter: string, cheat: () => boolean, rnd: Rnd = Math.random): GuessResult {
  if (g.guessed.includes(letter) || g.lives <= 0) return { letter, hit: g.word.includes(letter), moved: false, won: false, lost: g.lives <= 0, repeat: true };
  const fam = families(g.pool, g.guessed, letter);
  const mine = patternOf(g.word, [...g.guessed, letter]);
  // The largest family; a tie goes to the one that does not contain the letter (a miss costs a life).
  let bestP = mine, best = fam.get(mine)!;
  for (const [p, list] of fam) {
    if (list.length > best.length || (list.length === best.length && !p.includes(letter) && bestP.includes(letter))) { bestP = p; best = list; }
  }
  let moved = false;
  if (bestP !== mine && cheat()) { g.word = best[Math.floor(rnd() * best.length)]; moved = true; }
  g.pool = fam.get(patternOf(g.word, [...g.guessed, letter]))!;  // everything consistent with the pattern now shown
  g.guessed.push(letter);
  const hit = g.word.includes(letter);
  if (!hit) g.lives -= 1;
  const won = [...g.word].every((c) => g.guessed.includes(c));
  return { letter, hit, moved, won, lost: !won && g.lives <= 0, repeat: false };
}
