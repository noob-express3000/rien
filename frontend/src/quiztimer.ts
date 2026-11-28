// The Study quiz clock (owner, 2026-11-26): every question gets 10 seconds; a pick or the end of the time settles it, and a
// moment later the quiz moves on. Pure logic with injectable timers so it can be tested; the bar itself is drawn in study.ts.
export const QUESTION_MS = 10_000;
export const FEEDBACK_MS = 900;  // how long the right/wrong mark stays before the next question

export interface Timers { set: (f: () => void, ms: number) => unknown; clear: (h: unknown) => void }
const real: Timers = { set: (f, ms) => setTimeout(f, ms), clear: (h) => clearTimeout(h as ReturnType<typeof setTimeout>) };

export interface QuestionClock {
  /** The person chose. False if the question was already settled (a late tap after the time ran out, or a second tap). */
  pick(): boolean;
  /** Stop everything: nothing fires afterwards (leaving the view). */
  cancel(): void;
  readonly settled: boolean;
}

/** Starts a question. `onSettle(picked)` fires once, at the pick or at timeout; `onAdvance()` fires FEEDBACK_MS later, once. */
export function startQuestion(onSettle: (picked: boolean) => void, onAdvance: () => void,
  opts: { ms?: number; feedbackMs?: number; timers?: Timers } = {}): QuestionClock {
  const t = opts.timers ?? real;
  const ms = opts.ms ?? QUESTION_MS, fb = opts.feedbackMs ?? FEEDBACK_MS;
  let done = false, dead = false;
  let handle: unknown = null;
  const settle = (picked: boolean) => {
    if (done || dead) return false;
    done = true;
    t.clear(handle);
    onSettle(picked);
    handle = t.set(() => { if (!dead) onAdvance(); }, fb);
    return true;
  };
  handle = t.set(() => { settle(false); }, ms);
  return {
    pick: () => settle(true),
    cancel: () => { dead = true; t.clear(handle); },
    get settled() { return done; },
  };
}

/** Fraction of the time left (1 at the start, 0 at the end), moved in whole `steps` so it never changes more than 1/s. */
export function barFraction(elapsedMs: number, ms = QUESTION_MS, steps = ms / 1000): number {
  const e = Math.min(Math.max(elapsedMs, 0), ms);
  return 1 - Math.floor((e / ms) * steps) / steps;
}
