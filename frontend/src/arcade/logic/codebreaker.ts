// Evil code-breaker (Mastermind) rules. The code is PEGS pegs from COLOURS colours, repeats allowed. When Rien cheats it may switch
// to ANY code that gives the same feedback as before for every earlier guess, and picks the one whose feedback to THIS guess
// tells you the least (the largest group of still-possible codes, never the all-exact win while another group exists).
// Pure code, no DOM. 1296 codes, so scanning all of them each guess is instant.

export const PEGS = 4;
export const COLOURS = 6;
export const GUESS_LIMIT = 10;  // a sensible player needs 6 to 8, even against a code that dodges every time
export type Code = readonly number[];
export type Rnd = () => number;
export interface Feedback { exact: number; colour: number }
export interface Turn { guess: Code; fb: Feedback }

export const ALL_CODES: Code[] = Array.from({ length: COLOURS ** PEGS }, (_, n) =>
  Array.from({ length: PEGS }, (_, i) => Math.floor(n / COLOURS ** i) % COLOURS));

/** Exact: right colour in the right place. Colour: right colour in the wrong place (each peg counted once). */
export function feedback(secret: Code, guess: Code): Feedback {
  let exact = 0;
  const s = new Array<number>(COLOURS).fill(0), g = new Array<number>(COLOURS).fill(0);
  for (let i = 0; i < PEGS; i++) {
    if (secret[i] === guess[i]) exact++;
    else { s[secret[i]]++; g[guess[i]]++; }
  }
  let colour = 0;
  for (let c = 0; c < COLOURS; c++) colour += Math.min(s[c], g[c]);
  return { exact, colour };
}
const same = (a: Feedback, b: Feedback) => a.exact === b.exact && a.colour === b.colour;
const key = (f: Feedback) => f.exact * 10 + f.colour;

/** Every code that agrees with all the feedback shown so far. */
export const consistentWith = (turns: readonly Turn[]): Code[] =>
  ALL_CODES.filter((c) => turns.every((t) => same(feedback(c, t.guess), t.fb)));

export const randomCode = (rnd: Rnd = Math.random): Code => ALL_CODES[Math.floor(rnd() * ALL_CODES.length)];

/**
 * The code Rien would switch to for this guess, or null when switching gains nothing (it keeps the current code, or only the win is
 * left). It is the largest feedback group of the codes still possible; ties go to fewer exact pegs.
 */
export function evilCode(turns: readonly Turn[], guess: Code, current: Code, rnd: Rnd = Math.random): Code | null {
  const groups = new Map<number, Code[]>();
  for (const c of consistentWith(turns)) {
    const k = key(feedback(c, guess));
    (groups.get(k) ?? groups.set(k, []).get(k)!).push(c);
  }
  const win = key({ exact: PEGS, colour: 0 });
  let best: Code[] | null = null, bestKey = 0;
  for (const [k, list] of groups) {
    if (k === win && groups.size > 1) continue;
    if (!best || list.length > best.length || (list.length === best.length && k < bestKey)) { best = list; bestKey = k; }
  }
  if (!best) return null;
  if (best.includes(current) || best.some((c) => c.every((v, i) => v === current[i]))) return null;  // already as bad as it gets
  return best[Math.floor(rnd() * best.length)];
}

/**
 * One guess. `cheat` is asked only when switching would change the answer. Returns the feedback for this guess against the
 * (possibly new) code, which is also what is recorded in `turns`.
 */
export function guessOnce(turns: Turn[], secret: { code: Code }, guess: Code, cheat: () => boolean, rnd: Rnd = Math.random): { fb: Feedback; moved: boolean } {
  let moved = false;
  const alt = evilCode(turns, guess, secret.code, rnd);
  if (alt && cheat()) { secret.code = alt; moved = true; }
  const fb = feedback(secret.code, guess);
  turns.push({ guess, fb });
  return { fb, moved };
}
export const isWin = (fb: Feedback): boolean => fb.exact === PEGS;
