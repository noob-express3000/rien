// Rien says: instruction generation and judging. Pure rules, property-tested (riensays.test.ts).
// Obey ONLY instructions that begin with exactly "RIEN SAYS". Anything else is to be ignored (doing nothing is correct).

export type Rnd = () => number;
export type PadId = "green" | "red" | "blue" | "yellow";

/** Four pads. Each has a colour, a shape and a letter, so colour-blind players can play by shape or letter. */
export const PADS: { id: PadId; word: string; shape: "circle" | "square" | "triangle" | "diamond"; letter: string; hex: string }[] = [
  { id: "green", word: "GREEN", shape: "circle", letter: "G", hex: "#3ddc4a" },
  { id: "red", word: "RED", shape: "square", letter: "R", hex: "#ee4b3f" },
  { id: "blue", word: "BLUE", shape: "triangle", letter: "B", hex: "#4a86f0" },
  { id: "yellow", word: "YELLOW", shape: "diamond", letter: "Y", hex: "#f0cf3a" },
];
export const pad = (id: PadId) => PADS.find((p) => p.id === id) as (typeof PADS)[number];

export interface Instruction {
  /** The big words shown, for example "RIEN SAYS: tap green". */
  text: string;
  /** For the "word" and "ink" kinds: a colour word shown in a different ink, under the text. */
  word?: { id: PadId; ink: PadId };
  /** True when the instruction starts with exactly RIEN SAYS. */
  obey: boolean;
  /** The pad to tap, or null when the right move is to do nothing (every ignored instruction, and "don't tap"). */
  expect: PadId | null;
  kind: "says" | "plain" | "said" | "dont" | "lookalike" | "word" | "ink" | "shape" | "plainword";
  /** True when it is one of the nasty wordings. */
  nasty: boolean;
  /** Milliseconds you have. */
  limit: number;
}

/** The oracle: does this text begin with exactly "RIEN SAYS"? Used by the generator's tests as an independent check. */
export const isRienSays = (text: string): boolean => /^RIEN SAYS(?![A-Za-z])/.test(text);

const LOOKALIKES = ["RIEN SAID", "RIEN SAY", "REIN SAYS", "SIMON SAYS", "RIEN SAYING"];
export const LIMIT = { mild: 3600, nasty: 3000 };

const pick = <T>(xs: readonly T[], rnd: Rnd): T => xs[Math.min(xs.length - 1, Math.floor(rnd() * xs.length))];
const colour = (rnd: Rnd) => pick(PADS, rnd).id;
const other = (id: PadId, rnd: Rnd): PadId => pick(PADS.filter((p) => p.id !== id), rnd).id;

/**
 * One instruction. `nasty` is the director's cheat (run.cheats()): the near-miss wordings, mismatched ink, "don't tap" and shape
 * instructions. Otherwise the plain ones. Roughly half are real RIEN SAYS, so there is always something to tap.
 */
export function next(rnd: Rnd, nasty: boolean): Instruction {
  const obey = rnd() < 0.55;
  const limit = nasty ? LIMIT.nasty : LIMIT.mild;
  const mk = (i: Omit<Instruction, "limit" | "nasty"> & { nasty?: boolean }): Instruction => ({ limit, nasty: false, ...i });
  const c = colour(rnd), cn = pad(c).word.toLowerCase();
  if (obey) {
    const kind = nasty ? pick(["says", "dont", "word", "ink", "shape", "word", "ink"] as const, rnd) : "says";
    if (kind === "dont") return mk({ text: "RIEN SAYS don't tap", obey: true, expect: null, kind, nasty: true });
    if (kind === "word" || kind === "ink") {
      const w = colour(rnd), ink = other(w, rnd);
      return mk({ text: `RIEN SAYS: tap the ${kind === "word" ? "WORD" : "INK"}`, word: { id: w, ink }, obey: true, expect: kind === "word" ? w : ink, kind, nasty: true });
    }
    if (kind === "shape") {
      const p = pick(PADS, rnd);
      return mk({ text: `RIEN SAYS: tap the ${p.shape}`, obey: true, expect: p.id, kind, nasty: true });
    }
    return mk({ text: `RIEN SAYS: tap ${cn}`, obey: true, expect: c, kind: "says" });
  }
  const kind = nasty ? pick(["lookalike", "lookalike", "plainword", "said"] as const, rnd) : pick(["plain", "said"] as const, rnd);
  if (kind === "lookalike") return mk({ text: `${pick(LOOKALIKES, rnd)}: tap ${cn}`, obey: false, expect: null, kind, nasty: true });
  if (kind === "plainword") {
    const w = colour(rnd);
    return mk({ text: "Tap the WORD", word: { id: w, ink: other(w, rnd) }, obey: false, expect: null, kind, nasty: true });
  }
  if (kind === "said") return mk({ text: `Rien said: tap ${cn}`, obey: false, expect: null, kind });
  return mk({ text: `Tap ${cn}`, obey: false, expect: null, kind: "plain" });
}

/** A response: the pad tapped, or "none" (the time ran out without a tap). */
export type Response = PadId | "none";

export const judge = (i: Instruction, r: Response): boolean => (i.expect === null ? r === "none" : r === i.expect);

export const LIVES = 3;
export const TARGET = 15;

export interface Game { lives: number; right: number; done: boolean; won: boolean; mistakes: number }
export const start = (): Game => ({ lives: LIVES, right: 0, done: false, won: false, mistakes: 0 });

/** Score one answer. Right answers count toward the target; a wrong one costs a life. */
export function score(g: Game, correct: boolean): Game {
  if (g.done) return g;
  const n = { ...g };
  if (correct) n.right += 1; else { n.lives -= 1; n.mistakes += 1; }
  if (n.right >= TARGET) { n.done = true; n.won = true; } else if (n.lives <= 0) n.done = true;
  return n;
}

/** The director cheats less with every mistake you made (persistence softens it). */
export const nastyNow = (cheat: boolean, mistakes: number, rnd: Rnd): boolean => cheat && rnd() >= Math.min(0.9, 0.3 * mistakes);

/** What a perfect player answers. */
export const perfect = (i: Instruction): Response => i.expect ?? "none";
