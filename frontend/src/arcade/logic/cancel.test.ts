// Property-based tests (fast-check) for the cancel-the-subscription rules. Run: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import fc from "fast-check";
import { addLoop, begin, current, exitOnLeft, MAX_EXTRA, MAX_PRESSES, PATTERNS, plan, press, used, VARIANTS, WEAR_LIMIT, type PatternId, type State } from "./cancel.ts";
import { seeded } from "./mazecore.ts";

const RUNS = { numRuns: 300 };
const acts = fc.array(fc.constantFrom<"exit" | "trap">("exit", "trap"), { maxLength: 200 });

test("a plan starts with the hidden link, has one loop, no repeated screen, and a valid wording for each", () => {
  fc.assert(fc.property(fc.integer(), fc.integer({ min: 0, max: 5 }), (seed, extra) => {
    const steps = plan(seeded(seed), extra);
    assert.equal(steps[0].id, "hidden");
    assert.equal(steps.filter((s) => s.id === "loop").length, 1);
    assert.notEqual(steps.findIndex((s) => s.id === "loop"), 0);
    assert.equal(new Set(steps.map((s) => s.id)).size, steps.length);
    assert.ok(steps.every((s) => s.variant >= 0 && s.variant < VARIANTS[s.id] && s.need >= 1 && s.need <= 2 + MAX_EXTRA));
  }), RUNS);
});

test("every screen has a reachable exit: a player who always takes the real way out finishes in exactly the exits asked", () => {
  fc.assert(fc.property(fc.integer(), fc.integer({ min: 0, max: 2 }), (seed, extra) => {
    let s = begin(plan(seeded(seed), extra));
    const total = s.steps.reduce((n, x) => n + x.need, 0);
    while (!s.done) s = press(s, "exit");
    assert.equal(s.presses, total);
    assert.equal(s.traps, 0);
  }), RUNS);
});

test("cancelling always ends within the cap, for any presses and any number of cheats by the director", () => {
  fc.assert(fc.property(fc.integer(), acts, fc.array(fc.boolean(), { maxLength: 200 }), (seed, list, cheats) => {
    let s: State = begin(plan(seeded(seed), 0));
    list.forEach((a, k) => {
      if (cheats[k]) s = addLoop(s);
      s = press(s, a);
    });
    assert.ok(s.presses <= Math.min(list.length, MAX_PRESSES));
    assert.ok(s.extra <= MAX_EXTRA);
    if (!s.done) assert.ok(s.presses < MAX_PRESSES);
  }), RUNS);
});

test("a player who falls for every trap is still let through, well before the backstop", () => {
  fc.assert(fc.property(fc.integer(), fc.integer({ min: 0, max: 2 }), (seed, extra) => {
    let s = begin(plan(seeded(seed), extra));
    // The director cheats at every chance it has.
    while (!s.done) { s = addLoop(s); s = press(s, "trap"); }
    assert.ok(s.presses < MAX_PRESSES);
    assert.ok(s.traps <= s.steps.length * (WEAR_LIMIT + MAX_EXTRA + 1) * 2);
    assert.equal(s.i, s.steps.length);
  }), RUNS);
});

test("traps never move you forward before the screen wears down, and wear resets on the next screen", () => {
  fc.assert(fc.property(fc.integer(), (seed) => {
    let s = begin(plan(seeded(seed), 0));
    const first = s.steps[0].id;
    for (let k = 1; k < WEAR_LIMIT; k++) { s = press(s, "trap"); assert.equal(current(s)?.id, first); assert.equal(s.gaveUp, false); }
    s = press(s, "trap");  // the screen gives up
    assert.equal(s.gaveUp, true);
    assert.equal(s.wear, 0);
    assert.notEqual(current(s)?.id, first);
  }), RUNS);
});

test("addLoop only changes the loop screen, and only up to the limit", () => {
  fc.assert(fc.property(fc.integer(), fc.integer({ min: 1, max: 6 }), (seed, tries) => {
    let s = begin(plan(seeded(seed), 0));
    const before = s.steps.map((x) => x.need);
    s = addLoop(s);  // on the hidden screen: nothing happens
    assert.deepEqual(s.steps.map((x) => x.need), before);
    while (current(s)?.id !== "loop") s = press(s, "exit");
    const need = current(s)?.need ?? 0;
    for (let k = 0; k < tries; k++) s = addLoop(s);
    assert.equal(current(s)?.need, need + Math.min(tries, MAX_EXTRA));
  }), RUNS);
});

test("the end screen can name every trick used, each with a name and a one-sentence explanation", () => {
  fc.assert(fc.property(fc.integer(), (seed) => {
    const ids = used(begin(plan(seeded(seed), 0)));
    for (const id of ids as PatternId[]) {
      assert.ok(PATTERNS[id].name.length > 3);
      assert.ok(PATTERNS[id].how.endsWith(".") && !/\d/.test(PATTERNS[id].how), "one plain sentence, no numbers");
    }
  }), RUNS);
});

test("the real button swaps sides on every round of the loop", () => {
  fc.assert(fc.property(fc.integer({ min: 0, max: 5 }), fc.integer({ min: 0, max: 8 }), (v, k) => {
    assert.notEqual(exitOnLeft(v, k), exitOnLeft(v, k + 1));
  }), RUNS);
});
