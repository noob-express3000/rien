// Property-based tests (fast-check) for mimic chests. Run: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import fc from "fast-check";
import { CHESTS, legalChest, LIVES, outcome, placeMimic, predictChest, TREASURES, type Chest } from "./mimic.ts";

const chest = fc.constantFrom<Chest>("L", "M", "R");
const history = fc.array(chest, { maxLength: 30 });
const rnd = fc.double({ min: 0, max: 1, noNaN: true, maxExcluded: true });
const RUNS = { numRuns: 300 };

test("the mimic is always in one of the three chests, whatever the model says", () => {
  fc.assert(fc.property(history, fc.boolean(), fc.anything(), rnd, (h, cheat, model, r) => {
    assert.ok(CHESTS.includes(placeMimic({ history: h, cheat, model, rnd: r })));
  }), RUNS);
  assert.equal(legalChest(" m "), "M");
  assert.equal(legalChest("MM"), null);
  assert.equal(legalChest(1), null);
});

test("without the cheat every chest can hold the mimic, and your history changes nothing", () => {
  fc.assert(fc.property(history, history, rnd, (a, b, r) => {
    assert.equal(placeMimic({ history: a, cheat: false, rnd: r }), placeMimic({ history: b, cheat: false, model: "L", rnd: r }));
  }), RUNS);
  assert.deepEqual([0, 0.4, 0.9].map((r) => placeMimic({ history: [], cheat: false, rnd: r })), ["L", "M", "R"]);
});

test("a creature of habit is read: always the same chest is predicted to be picked again", () => {
  fc.assert(fc.property(chest, fc.integer({ min: 1, max: 30 }), rnd, (c, n, r) => {
    assert.equal(predictChest(Array<Chest>(n).fill(c), r), c);
  }), RUNS);
});

test("always winnable: a player who avoids the predicted chest is never caught, cheat or no cheat", () => {
  fc.assert(fc.property(fc.array(fc.boolean(), { minLength: 1, maxLength: 40 }), rnd, (cheats, r) => {
    const mine: Chest[] = [];
    for (const cheat of cheats) {
      const expected = predictChest(mine, r);
      const pick = CHESTS.find((c) => c !== expected) as Chest;  // you know what it expects, so go elsewhere
      const mimic = placeMimic({ history: mine, cheat, rnd: r });
      if (cheat) assert.notEqual(pick, mimic, "the cheat only knows your past, so it cannot follow you");
      mine.push(pick);
    }
  }), RUNS);
});

test("the game ends after enough treasure or the last life, never both", () => {
  assert.equal(outcome(TREASURES, LIVES - 1), "won");
  assert.equal(outcome(TREASURES - 1, LIVES), "lost");
  assert.equal(outcome(0, 0), null);
  fc.assert(fc.property(fc.integer({ min: 0, max: 9 }), fc.integer({ min: 0, max: 9 }), (t, h) => {
    const o = outcome(t, h);
    assert.equal(o === "lost", h >= LIVES);
    assert.equal(o === "won", h < LIVES && t >= TREASURES);
  }), RUNS);
});
