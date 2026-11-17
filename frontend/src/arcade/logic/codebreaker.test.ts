// Property-based tests (fast-check) for evil code-breaker. Run: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import fc from "fast-check";
import { ALL_CODES, COLOURS, GUESS_LIMIT, PEGS, consistentWith, feedback, guessOnce, isWin, randomCode, type Code, type Turn } from "./codebreaker.ts";

const RUNS = { numRuns: 200 };
const lcg = (seed: number) => { let s = seed >>> 0; return () => ((s = (Math.imul(s, 1664525) + 1013904223) >>> 0) / 2 ** 32); };
const code = fc.array(fc.integer({ min: 0, max: COLOURS - 1 }), { minLength: PEGS, maxLength: PEGS });
const guesses = fc.array(code, { minLength: 1, maxLength: 14 });
const bits = fc.array(fc.boolean(), { minLength: 14, maxLength: 14 });

test("feedback is the classic scoring", () => {
  assert.deepEqual(feedback([0, 0, 1, 1], [0, 1, 0, 1]), { exact: 2, colour: 2 });
  assert.deepEqual(feedback([0, 0, 0, 0], [0, 1, 1, 1]), { exact: 1, colour: 0 });
  assert.deepEqual(feedback([0, 1, 2, 3], [3, 2, 1, 0]), { exact: 0, colour: 4 });
  assert.deepEqual(feedback([1, 2, 3, 4], [1, 2, 3, 4]), { exact: 4, colour: 0 });
});

test("after any guesses and any cheat decisions, the code matches the feedback of every guess shown", () => {
  fc.assert(fc.property(fc.integer(), guesses, bits, (seed, gs, cheats) => {
    const rnd = lcg(seed), secret = { code: randomCode(rnd) }, turns: Turn[] = [];
    gs.forEach((g, i) => {
      guessOnce(turns, secret, g as Code, () => cheats[i], rnd);
      for (const t of turns) assert.deepEqual(feedback(secret.code, t.guess), t.fb, "the current code must explain every clue shown");
      assert.ok(consistentWith(turns).some((c) => c.every((v, k) => v === secret.code[k])));
    });
  }), RUNS);
});

test("at odds 0 it is plain Mastermind: the code never changes", () => {
  fc.assert(fc.property(fc.integer(), guesses, (seed, gs) => {
    const rnd = lcg(seed), secret = { code: randomCode(rnd) }, first = secret.code, turns: Turn[] = [];
    for (const g of gs) assert.equal(guessOnce(turns, secret, g as Code, () => false, rnd).moved, false);
    assert.equal(secret.code, first);
  }), RUNS);
});

test("an evil Rien always leaves a way out: a player who guesses a still-possible code wins within the limit, even if it cheats every time", () => {
  let worst = 0;
  for (let seed = 1; seed <= 150; seed++) {
    const rnd = lcg(seed), secret = { code: randomCode(rnd) }, turns: Turn[] = [];
    let n = 0, done = false;
    while (!done && n < 40) {
      const pool = consistentWith(turns);
      const guess = n === 0 ? [0, 0, 1, 1] : pool[Math.floor(rnd() * pool.length)];  // a sensible player: any code that fits the clues
      n++;
      done = isWin(guessOnce(turns, secret, guess, () => true, rnd).fb);
    }
    assert.ok(done, "must terminate");
    worst = Math.max(worst, n);
  }
  console.log(`  worst guesses for a "guess anything possible" player against an always-cheating Rien: ${worst} (limit ${GUESS_LIMIT})`);
  assert.ok(worst <= GUESS_LIMIT, `needed ${worst}`);
});

test("scanning all codes is fast", () => {
  const rnd = lcg(7), secret = { code: randomCode(rnd) }, turns: Turn[] = [];
  const t = performance.now();
  for (let i = 0; i < 6; i++) guessOnce(turns, secret, ALL_CODES[(i * 211) % ALL_CODES.length], () => true, rnd);
  const ms = performance.now() - t;
  console.log(`  six evil guesses took ${ms.toFixed(1)} ms`);
  assert.ok(ms < 150);
});
