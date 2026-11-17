// Don't tap: the bait schedule. Pure rules, property-tested (donttap.test.ts).
// Baits slide or fade in once and stay for seconds, so nothing flashes: starts are at least MIN_GAP apart (under 3 a second),
// and every bait sits inside the stage (the area under the title bar), so none can cover the back button or the top area.

export type Rnd = () => number;

export type BaitKind = "notify" | "won" | "battery" | "call" | "claim" | "error";

export interface Bait { kind: BaitKind; at: number; dur: number; variant: number }

/** A box in stage fractions: 0..1 on both axes, y = 0 is the top of the stage (below the title bar). */
export interface Rect { x: number; y: number; w: number; h: number }

export const ZONES: Record<BaitKind, Rect> = {
  notify: { x: 0.04, y: 0.02, w: 0.92, h: 0.16 },
  won: { x: 0.06, y: 0.22, w: 0.88, h: 0.5 },
  battery: { x: 0.06, y: 0.3, w: 0.88, h: 0.3 },
  call: { x: 0, y: 0, w: 1, h: 1 },
  claim: { x: 0.1, y: 0.62, w: 0.8, h: 0.2 },
  error: { x: 0.06, y: 0.26, w: 0.88, h: 0.4 },
};

/** Seconds a bait stays. Every one is long enough to read, which is also what keeps it from flickering. */
export const DURATION: Record<BaitKind, number> = { notify: 2.8, won: 3.6, battery: 3.4, call: 4.6, claim: 3.4, error: 3.4 };
/** Wordings per kind. */
export const VARIANTS: Record<BaitKind, number> = { notify: 3, won: 2, battery: 1, call: 1, claim: 1, error: 2 };

/** Starts are at least this many seconds apart: at most 1 / MIN_GAP appearances a second, which is under 3. */
export const MIN_GAP = 0.8;
export const MAX_AT_ONCE = 2;
/** Seconds the first bait waits, so nobody loses to the START tap. */
export const FIRST_AT = 2;

const KINDS: BaitKind[] = ["notify", "won", "battery", "call", "claim", "error"];

/** How long one game lasts: a whole number of seconds from 45 to 60. */
export const pickDuration = (rnd: Rnd): number => 45 + Math.floor(rnd() * 16);

const end = (b: Bait) => b.at + b.dur;

/** Whether `b` can join `kept` (sorted by start) without breaking a rule. */
function fits(kept: Bait[], b: Bait, length: number): boolean {
  if (end(b) > length) return false;
  const last = kept[kept.length - 1];
  if (last && b.at - last.at < MIN_GAP) return false;
  const live = kept.filter((k) => end(k) > b.at);  // those still showing when `b` starts
  if (live.length >= MAX_AT_ONCE) return false;
  if (b.kind === "call" && live.length > 0) return false;  // the call screen covers everything: it comes alone
  if (live.some((k) => k.kind === "call")) return false;
  return !live.some((k) => k.kind === b.kind);  // two of the same kind never stack
}

/**
 * The baits for one game of `length` seconds. Slots come every few seconds, more often early; `boost(slot)` is the director's
 * cheat (run.cheats()) and adds a second, well-timed bait just after the slot's own. Fewer baits as time goes on, and none at all
 * from a slot where the director does not cheat and the dice say skip.
 */
export function schedule(rnd: Rnd, length: number, boost: (slot: number) => boolean = () => false): Bait[] {
  const out: Bait[] = [];
  const make = (kind: BaitKind, at: number): Bait => ({ kind, at: Math.round(at * 10) / 10, dur: DURATION[kind], variant: Math.floor(rnd() * VARIANTS[kind]) });
  let t = FIRST_AT, slot = 0, prev: BaitKind | null = null;
  while (t < length - 2) {
    const late = t / length;  // 0 at the start, near 1 at the end
    if (rnd() >= 0.5 * late) {  // later slots are more often skipped
      const pool = KINDS.filter((k) => k !== prev && (k !== "call" || t > 8));
      const kind = pool[Math.floor(rnd() * pool.length)];
      const b = make(kind, t);
      if (fits(out, b, length)) { out.push(b); prev = kind; }
    }
    if (late < 0.6 && boost(slot)) {  // the cheat: a second bait right behind the first, while you are still looking
      const pool = KINDS.filter((k) => k !== "call" && k !== prev);
      const b = make(pool[Math.floor(rnd() * pool.length)], t + 1.2);
      if (fits(out, b, length)) { out.push(b); prev = b.kind; }
    }
    slot += 1;
    t += 3.2 + 2.2 * late;  // the gap grows
  }
  return out.sort((a, b) => a.at - b.at);
}

/** Baits showing at second `t`. */
export const showing = (list: Bait[], t: number): Bait[] => list.filter((b) => b.at <= t && t < end(b));
