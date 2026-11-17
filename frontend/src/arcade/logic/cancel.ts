// Cancel the subscription: the dark-pattern catalogue and the step sequencing. Pure rules, property-tested (cancel.test.ts).
// Every screen has one real way out ("exit") and traps ("trap"). A trap never moves you forward, except that a screen gives up
// after WEAR_LIMIT traps (persistence wears it down), and a hard cap on presses means the run always ends.

export type Rnd = () => number;

export type PatternId = "hidden" | "shaming" | "preticked" | "countdown" | "loop" | "pause" | "nag";

/** The catalogue: the name shown on the end screen, and one plain sentence on how the trick works. */
export const PATTERNS: Record<PatternId, { name: string; how: string }> = {
  hidden: { name: "Hidden cancel link",
    how: "The way out is small and tucked among other links, while staying gets the big button." },
  shaming: { name: "Confirmshaming",
    how: "The decline button is worded to make saying no feel foolish." },
  preticked: { name: "Pre-ticked box",
    how: "The option that favours the seller is already ticked, so doing nothing agrees to it." },
  countdown: { name: "Fake countdown",
    how: "A clock pushes you to act fast, and it simply starts again when it runs out." },
  loop: { name: "Are-you-sure loop",
    how: "The same question comes back more than once, and the buttons swap places so a habitual tap picks the wrong one." },
  pause: { name: "Pause instead",
    how: "A softer offer stands between you and the thing you asked for, hoping you take it to skip the hassle." },
  nag: { name: "Nag that re-opens",
    how: "The offer you closed opens again, counting on you to give up before it does." },
};

/** One screen. `need` = how many exits it takes to get past it (the loop asks several times; the nag re-opens once). */
export interface Step { id: PatternId; need: number; variant: number }

/** Traps on one screen before it gives up and lets you through. */
export const WEAR_LIMIT = 3;
/** Extra loop rounds the director may add by cheating, at most. */
export const MAX_EXTRA = 2;
/** The run ends here whatever happens: a backstop, since the wear limit already ends it far sooner. */
export const MAX_PRESSES = 80;
/** Number of wordings per screen, for `variant`. */
export const VARIANTS: Record<PatternId, number> = { hidden: 2, shaming: 2, preticked: 1, countdown: 2, loop: 3, pause: 1, nag: 2 };

const MIDDLE: PatternId[] = ["shaming", "preticked", "countdown", "pause", "nag"];

function shuffled<T>(xs: readonly T[], rnd: Rnd): T[] {
  const a = [...xs];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(rnd() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

/** The sequence for one run: the hidden link first, then three of the other screens, with the loop somewhere after the first. */
export function plan(rnd: Rnd, extraLoops = 0): Step[] {
  const ids: PatternId[] = shuffled(MIDDLE, rnd).slice(0, 3);
  ids.splice(Math.floor(rnd() * (ids.length + 1)), 0, "loop");
  const all: PatternId[] = ["hidden", ...ids];
  const extra = Math.min(MAX_EXTRA, Math.max(0, Math.floor(extraLoops)));
  return all.map((id) => ({
    id, variant: Math.min(VARIANTS[id] - 1, Math.floor(rnd() * VARIANTS[id])),
    need: id === "loop" ? 2 + extra : id === "nag" ? 2 : 1,
  }));
}

export interface State {
  steps: Step[];
  i: number;          // current screen
  progress: number;   // exits done on this screen
  wear: number;       // traps fallen for on this screen
  traps: number;      // traps fallen for in the whole run
  presses: number;
  extra: number;      // loop rounds added by the director so far
  done: boolean;
  /** True when the last press was a trap that wore the screen down (so the UI can say it gave up). */
  gaveUp: boolean;
}

export function begin(steps: Step[]): State {
  const extra = Math.max(0, ...steps.filter((x) => x.id === "loop").map((x) => x.need - 2));  // rounds the plan already added
  return { steps, i: 0, progress: 0, wear: 0, traps: 0, presses: 0, extra, done: steps.length === 0, gaveUp: false };
}

export const current = (s: State): Step | null => (s.done ? null : s.steps[s.i] ?? null);

/** Press the real way out ("exit") or a trap. Returns a new state. */
export function press(s: State, act: "exit" | "trap"): State {
  if (s.done) return s;
  const n: State = { ...s, steps: s.steps.map((x) => ({ ...x })), presses: s.presses + 1, gaveUp: false };
  let advance = act === "exit";
  if (act === "trap") {
    n.traps += 1;
    n.wear += 1;
    if (n.wear >= WEAR_LIMIT) { advance = true; n.gaveUp = true; }
  }
  if (advance) {
    n.progress += 1;
    if (n.progress >= n.steps[n.i].need) {
      n.i += 1; n.progress = 0; n.wear = 0;
      if (n.i >= n.steps.length) n.done = true;
    }
  }
  if (n.presses >= MAX_PRESSES) n.done = true;
  return n;
}

/** The director adds one more "are you sure?" to the loop you are in (never more than MAX_EXTRA, never on other screens). */
export function addLoop(s: State): State {
  const c = current(s);
  if (!c || c.id !== "loop" || s.extra >= MAX_EXTRA) return s;
  return { ...s, extra: s.extra + 1, steps: s.steps.map((x, k) => (k === s.i ? { ...x, need: x.need + 1 } : { ...x })) };
}

/** The tricks this run used, in the order they appeared, for the end screen. */
export const used = (s: State): PatternId[] => s.steps.map((x) => x.id);

/** Which side the real button is on for "are you sure?" round `k`: it alternates, starting on the side given by the variant. */
export const exitOnLeft = (variant: number, k: number): boolean => (variant + k) % 2 === 0;
