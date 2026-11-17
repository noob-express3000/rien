// Property-based tests (fast-check) for the dollar auction. Run: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import fc from "fast-check";
import { AUCTIONS, CAP_MAX, CAP_MIN, CEILING, drawCap, drawOpen, matchWon, PRIZE, rienReply, settle, STEP } from "./auction.ts";

const RUNS = { numRuns: 300 };
const bid = fc.integer({ min: 1, max: CEILING / STEP }).map((n) => n * STEP);
const anything = fc.anything();

test("every limit Rien can draw is a step between CAP_MIN and CAP_MAX, below the prize", () => {
  fc.assert(fc.property(fc.double({ min: 0, max: 1, noDefaultInfinity: true, noNaN: true }), (r) => {
    const c = drawCap(r);
    assert.ok(c >= CAP_MIN && c <= CAP_MAX && c % STEP === 0 && c < PRIZE);
    assert.ok([STEP, 2 * STEP].includes(drawOpen(r)));
  }), RUNS);
});

test("the money adds up: both bids are paid, the prize goes to one side, or nobody if you never bid", () => {
  fc.assert(fc.property(bid, bid, fc.constantFrom("you", "rien"), (y, r, f) => {
    const n = settle(y, r, f);
    assert.ok(n.sold);
    assert.equal(n.you + n.rien, PRIZE - y - r);
    assert.equal(n.you, f === "you" ? -y : PRIZE - y);
  }), RUNS);
  fc.assert(fc.property(bid, (r) => {
    const n = settle(0, r, "you");
    assert.deepEqual(n, { you: 0, rien: -r, sold: false });
  }), RUNS);
});

test("whatever the model says, Rien only raises by exactly one step and never above the ceiling", () => {
  fc.assert(fc.property(bid, bid, anything, fc.boolean(), fc.integer({ min: CAP_MIN, max: CAP_MAX }), (you, rien, model, rigged, cap) => {
    const r = rienReply({ you, rien, model, rigged, cap });
    assert.ok(r === "RAISE" || r === "FOLD");
    if (r === "RAISE") assert.ok(you + STEP <= CEILING && you + STEP > rien);
  }), RUNS);
});

/** Play one auction where you raise every time until `quit` says stop; returns your and Rien's net. */
function play(open: number, rigged: boolean, cap: number, models: unknown[], quit: (you: number, rien: number) => boolean) {
  let rien = open, you = 0, i = 0;
  for (;;) {
    if (quit(you, rien)) return settle(you, rien, "you");
    you = rien + STEP;
    if (you > CEILING) return settle(you - STEP, rien, "you");
    if (rienReply({ you, rien, model: models[i++ % Math.max(1, models.length)], rigged, cap }) === "FOLD") return settle(you, rien, "rien");
    rien = you + STEP;
  }
}

test("always winnable by walking away: folding before you bid wins the match against any rigging", () => {
  fc.assert(fc.property(fc.array(fc.record({ open: fc.double({ min: 0, max: 1, noNaN: true }), rigged: fc.boolean() }),
    { minLength: AUCTIONS, maxLength: AUCTIONS }), (autos) => {
    let you = 0, rien = 0;
    for (const a of autos) { const n = play(drawOpen(a.open), a.rigged, CAP_MIN, [], () => true); you += n.you; rien += n.rien; }
    assert.ok(matchWon(you, rien));
    assert.equal(you, 0);
  }), RUNS);
});

test("persistence pays: once the director stops rigging, following Rien up always ends with a profit", () => {
  fc.assert(fc.property(fc.double({ min: 0, max: 1, noNaN: true }), fc.double({ min: 0, max: 1, noNaN: true }), fc.array(anything, { maxLength: 8 }),
    (o, c, models) => {
      const cap = drawCap(c);
      const n = play(drawOpen(o), false, cap, models, () => false);
      assert.ok(n.sold && n.you >= PRIZE - (CAP_MAX + STEP) && n.you > 0, "you took the prize for less than it is worth");
    }), RUNS);
});

test("the trap is real in a rigged auction: following Rien to the end costs you more than the prize", () => {
  fc.assert(fc.property(fc.double({ min: 0, max: 1, noNaN: true }), fc.array(anything, { maxLength: 8 }), (o, models) => {
    const n = play(drawOpen(o), true, CAP_MIN, models, () => false);
    assert.ok(n.you < 0 && n.rien < 0, "both sides end up paying for the prize");
  }), RUNS);
});

test("a match is won with a positive total or by finishing ahead of Rien", () => {
  assert.ok(matchWon(10, 50)); assert.ok(matchWon(0, -5)); assert.ok(!matchWon(-5, 85)); assert.ok(!matchWon(0, 0));
});
