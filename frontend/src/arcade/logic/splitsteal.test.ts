// Property-based tests (fast-check) for split or steal. Run: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import fc from "fast-check";
import { finished, legalPick, payoff, PICKS, predictSplit, rienMove, ROUND_CAP, type Pick } from "./splitsteal.ts";

const pick = fc.constantFrom<Pick>("SPLIT", "STEAL");
const history = fc.array(pick, { maxLength: 30 });
const anything = fc.anything();
const RUNS = { numRuns: 300 };

test("the payoff table: a thief beats a splitter, mutual splitting beats mutual stealing", () => {
  for (const a of PICKS) for (const b of PICKS) {
    const [x, y] = payoff(a, b), [y2, x2] = payoff(b, a);
    assert.deepEqual([x, y], [x2, y2], "the table is symmetric");
  }
  assert.deepEqual(payoff("SPLIT", "SPLIT"), [3, 3]);
  assert.deepEqual(payoff("STEAL", "SPLIT"), [5, 0]);
  assert.deepEqual(payoff("STEAL", "STEAL"), [1, 1]);
});

test("whatever the model says, Rien's pick is always one of the two legal moves", () => {
  fc.assert(fc.property(history, anything, fc.option(pick, { nil: null }), fc.option(pick, { nil: null }), (h, model, peek, prev) => {
    assert.ok(PICKS.includes(rienMove({ history: h, model, peek }, prev)));
  }), RUNS);
  assert.equal(legalPick("steal "), "STEAL");
  assert.equal(legalPick("SPLIT AND STEAL"), null);
  assert.equal(legalPick(3), null);
});

test("round one is always SPLIT, even when the director cheats or the model says steal", () => {
  fc.assert(fc.property(anything, fc.option(pick, { nil: null }), (model, peek) => {
    assert.equal(rienMove({ history: [], model, peek }), "SPLIT");
  }), RUNS);
});

test("the prediction is a probability, and a long run of trust is predicted to continue", () => {
  fc.assert(fc.property(history, (h) => { const p = predictSplit(h); assert.ok(p >= 0 && p <= 1); }), RUNS);
  assert.ok(predictSplit(Array(5).fill("SPLIT")) >= 0.6);
  assert.ok(predictSplit(Array(5).fill("STEAL")) < 0.6);
});

test("always winnable: stealing from round one never loses, however Rien is cheated or advised", () => {
  fc.assert(fc.property(fc.array(fc.record({ model: anything, peeks: fc.boolean() }), { minLength: ROUND_CAP, maxLength: ROUND_CAP }),
    fc.integer({ min: 8, max: 20 }), (turns, target) => {
      const mine: Pick[] = [];
      let you = 0, rien = 0, prev: Pick | null = null, over: "you" | "rien" | null = null;
      for (const t of turns) {
        if (over) break;
        const r = rienMove({ history: mine, model: t.model, peek: t.peeks ? "STEAL" : null }, prev);
        const [a, b] = payoff("STEAL", r);
        mine.push("STEAL"); you += a; rien += b; prev = r;
        over = finished(you, rien, mine.length, target);
      }
      assert.equal(over, "you");
    }), RUNS);
});

test("fair rounds: with no peek, Rien's choice cannot depend on what you pick this round", () => {
  fc.assert(fc.property(history, anything, fc.option(pick, { nil: null }), (h, model, prev) => {
    // `peek` is the only way a current pick can enter; absent, the same inputs give the same answer
    assert.equal(rienMove({ history: h, model }, prev), rienMove({ history: h, model, peek: null }, prev));
  }), RUNS);
});

test("a tie at the cap goes to Rien; reaching the target ends it early", () => {
  assert.equal(finished(10, 10, ROUND_CAP, 15), "rien");
  assert.equal(finished(11, 10, ROUND_CAP, 15), "you");
  assert.equal(finished(15, 9, 5, 15), "you");
  assert.equal(finished(9, 9, 5, 15), null);
});

test("from level 2 round one can be cheated: a peek in round one steals, without one it still splits", () => {
  assert.equal(rienMove({ history: [], peek: "STEAL", firstRound: true }), "STEAL");
  assert.equal(rienMove({ history: [], peek: null, firstRound: true }), "SPLIT");
  assert.equal(rienMove({ history: [], peek: "STEAL" }), "SPLIT", "level 1: round one stays clean");
});
