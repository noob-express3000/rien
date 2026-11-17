// Liar's dice rules, pure and property-tested (liarsdice.test.ts). Ones are NOT wild. Nothing here touches the DOM, so the game file
// only draws, and every rule that keeps the game fair to play (a legal raise, a real call) lives where the tests can reach it.

export interface Bid { count: number; face: number }
/** What the opponent does on its turn: raise (always legal) or call the bid before it. */
export type Decision = { call: true } | { call: false; bid: Bid };

export const FACES = 6;
export const START_DICE = 5;

export const bidText = (b: Bid): string => `${b.count}x${b.face}`;

const isInt = (v: unknown): v is number => typeof v === "number" && Number.isInteger(v);

/** A raise is more dice of any face, or the same count of a higher face. `total` is every die on the table. */
export function legalRaise(prev: Bid | null, next: Bid, total: number): boolean {
  if (!isInt(next.count) || !isInt(next.face) || next.face < 1 || next.face > FACES || next.count < 1 || next.count > total) return false;
  return !prev || next.count > prev.count || (next.count === prev.count && next.face > prev.face);
}

/** Every legal raise, lowest first. Empty when the bid is already "all the dice, all sixes": then only a call is left. */
export function raises(prev: Bid | null, total: number): Bid[] {
  const out: Bid[] = [];
  for (let count = prev?.count ?? 1; count <= total; count++) {
    for (let face = 1; face <= FACES; face++) if (legalRaise(prev, { count, face }, total)) out.push({ count, face });
  }
  return out;
}

export const tally = (dice: readonly number[], face: number): number => dice.filter((d) => d === face).length;

export interface Call { found: number; holds: boolean; loser: "you" | "rien" }
/** Reveal everything: the bid holds if at least that many of the face are showing. The bidder loses a die if it does not, else the caller does. */
export function resolveCall(bid: Bid, mine: readonly number[], theirs: readonly number[], caller: "you" | "rien"): Call {
  const found = tally(mine, bid.face) + tally(theirs, bid.face);
  const holds = found >= bid.count;
  const bidder = caller === "you" ? "rien" : "you";
  return { found, holds, loser: holds ? caller : bidder };
}

export const loseDie = (n: number): number => Math.max(0, n - 1);
export const roll = (n: number, rand: () => number): number[] => Array.from({ length: n }, () => 1 + Math.floor(rand() * FACES));

/** P(at least k of n unseen dice show one face): each die is that face with chance 1/6. */
export function tail(n: number, k: number): number {
  if (k <= 0) return 1;
  if (k > n) return 0;
  let p = 0;
  let c = 1;  // C(n, i), built up as i grows
  for (let i = 0; i <= n; i++) {
    if (i > 0) c = (c * (n - i + 1)) / i;
    if (i >= k) p += c * (1 / 6) ** i * (5 / 6) ** (n - i);
  }
  return Math.min(1, p);
}

/** How likely the bid is true, from what the bidder-to-be can see: its own dice plus `unknown` hidden ones. */
export const holdProb = (bid: Bid, own: readonly number[], unknown: number): number => tail(unknown, bid.count - tally(own, bid.face));

/**
 * The plain code opponent: a simple probability bidder. It calls a bid that is unlikely to be true, else makes the raise it
 * believes most (a little pressure for a bigger count). `noCall` is for when a peek says the bid was true.
 */
export function plainDecision(own: readonly number[], total: number, prev: Bid | null, rand: () => number, noCall = false): Decision {
  const unknown = Math.max(0, total - own.length);
  const options = raises(prev, total);
  if (prev && !noCall && options.length === 0) return { call: true };
  if (options.length === 0) throw new Error("no legal move");  // only reachable with noCall and a maximal bid: callers never do this
  const maxCount = prev ? prev.count + 1 : 1 + Math.floor(unknown / 6);
  const pool = options.filter((b) => b.count <= maxCount);
  const score = (b: Bid) => holdProb(b, own, unknown) + 0.05 * b.count + 0.01 * rand();
  const best = (pool.length ? pool : options).reduce((a, b) => (score(b) > score(a) ? b : a));
  if (prev && !noCall) {
    const pPrev = holdProb(prev, own, unknown);
    if (pPrev < 0.35 || holdProb(best, own, unknown) < 0.2) return { call: true };
  }
  return { call: false, bid: best };
}

/** Read a game-model answer ({count, face} or {call: true}); anything not legal right now is null, and the plain code plays. */
export function fromModel(raw: unknown, prev: Bid | null, total: number): Decision | null {
  if (!raw || typeof raw !== "object") return null;
  const m = raw as Record<string, unknown>;
  if (m.call === true) return prev ? { call: true } : null;
  const bid = { count: m.count as number, face: m.face as number };
  return legalRaise(prev, bid, total) ? { call: false, bid } : null;
}

/**
 * Rien's turn. The model's answer is used only if legal. The director's peek (`peek` = your dice, for this one decision) settles
 * only the call: it calls a false bid for certain and never calls a true one. Raising stays a guess, so it is beatable.
 */
export function decide(own: readonly number[], total: number, prev: Bid | null, model: unknown, peek: readonly number[] | null,
  rand: () => number): Decision {
  let d = fromModel(model, prev, total) ?? plainDecision(own, total, prev, rand);
  if (prev && peek) {
    const holds = tally(own, prev.face) + tally(peek, prev.face) >= prev.count;
    if (!holds) return { call: true };
    // the bid is true: never call it (unless nothing higher exists, when a call is the only legal move)
    if (d.call && raises(prev, total).length) d = plainDecision(own, total, prev, rand, true);
  }
  return d;
}
