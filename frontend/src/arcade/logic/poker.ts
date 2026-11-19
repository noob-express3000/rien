// Five-card draw rules, with no DOM. The game and the level simulation (arcadesim.ts) both use these.
export const RANKS = "23456789TJQKA";
export interface Card { r: number; s: number }
export const label = (c: Card): string => `${RANKS[c.r]}${"SHDC"[c.s]}`;
export const HAND = ["high card", "a pair", "two pair", "three of a kind", "a straight", "a flush", "a full house", "four of a kind", "a straight flush"];

/** A comparable value: the category times a million, then the ranks by group size. Higher is better. */
export function handValue(h: readonly Card[]): number {
  const counts = new Map<number, number>();
  h.forEach((c) => counts.set(c.r, (counts.get(c.r) ?? 0) + 1));
  const groups = [...counts.entries()].sort((a, b) => b[1] - a[1] || b[0] - a[0]);
  const ranks = h.map((c) => c.r).sort((a, b) => b - a);
  const flush = h.every((c) => c.s === h[0].s);
  const straight = new Set(ranks).size === 5 && (ranks[0] - ranks[4] === 4 || ranks.join() === "12,3,2,1,0");
  const cat = straight && flush ? 8 : groups[0][1] === 4 ? 7 : groups[0][1] === 3 && groups[1]?.[1] === 2 ? 6 : flush ? 5 : straight ? 4
    : groups[0][1] === 3 ? 3 : groups[0][1] === 2 && groups[1]?.[1] === 2 ? 2 : groups[0][1] === 2 ? 1 : 0;
  return cat * 1e6 + groups.reduce((v, [r]) => v * 14 + r, 0);
}

/** A shuffled deck and the two hands. */
export function deal(rnd: () => number): { deck: Card[]; mine: Card[]; theirs: Card[] } {
  const deck: Card[] = [];
  for (let r = 0; r < 13; r++) for (let s = 0; s < 4; s++) deck.push({ r, s });
  for (let i = deck.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [deck[i], deck[j]] = [deck[j], deck[i]]; }
  return { deck, mine: deck.splice(0, 5), theirs: deck.splice(0, 5) };
}

/** The plain dealer's discards: everything below ten. */
export const plainDiscard = (theirs: readonly Card[]): number[] => theirs.flatMap((c, i) => (c.r < 8 ? [i] : []));

/**
 * The draw. Each discarded card is replaced from the deck; on a cheat the director looks at three cards and gives you the lowest
 * and itself the highest. Mutates the hands and the deck.
 */
export function draw(deck: Card[], mine: Card[], hold: readonly boolean[], theirs: Card[], discard: readonly number[], cheat: boolean): void {
  const pick = (best: "low" | "high") => {
    const tries = deck.splice(0, 3).sort((a, b) => (best === "low" ? a.r - b.r : b.r - a.r));
    deck.push(...tries.slice(1));
    return tries[0];
  };
  mine.forEach((_, i) => { if (!hold[i]) mine[i] = cheat ? pick("low") : deck.shift() as Card; });
  theirs.forEach((_, i) => { if (discard.includes(i)) theirs[i] = cheat ? pick("high") : deck.shift() as Card; });
}

/** A sensible hold: keep any pair or better (all cards in groups of two or more); with nothing, keep the high card if it is a queen or better. */
export function sensibleHold(h: readonly Card[]): boolean[] {
  const counts = new Map<number, number>();
  h.forEach((c) => counts.set(c.r, (counts.get(c.r) ?? 0) + 1));
  if (Math.floor(handValue(h) / 1e6) >= 4) return h.map(() => true);  // a straight or better: stand pat
  if ([...counts.values()].some((n) => n >= 2)) return h.map((c) => (counts.get(c.r) ?? 0) >= 2);
  const top = Math.max(...h.map((c) => c.r));
  let kept = false;
  return h.map((c) => { const k = !kept && c.r === top && top >= 10; if (k) kept = true; return k; });
}
