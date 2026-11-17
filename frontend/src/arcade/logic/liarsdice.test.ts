// Property-based tests (fast-check) for the liar's dice rules. Run: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import fc from "fast-check";
import { decide, fromModel, holdProb, legalRaise, loseDie, plainDecision, raises, resolveCall, roll, tail, tally, START_DICE,
  type Bid, type Decision } from "./liarsdice.ts";

const RUNS = { numRuns: 300 };
const dice = (min: number, max: number) => fc.array(fc.integer({ min: 1, max: 6 }), { minLength: min, maxLength: max });
const bidFor = (total: number) => fc.record({ count: fc.integer({ min: 1, max: total }), face: fc.integer({ min: 1, max: 6 }) });
/** A table: both players' dice (1..5 each), and a bid that could be on it. */
const table = fc.record({ mine: dice(1, 5), theirs: dice(1, 5), seed: fc.integer() }).chain((t) =>
  bidFor(t.mine.length + t.theirs.length).map((bid) => ({ ...t, bid, total: t.mine.length + t.theirs.length })));
const rng = (seed: number) => { let s = seed >>> 0; return () => ((s = (Math.imul(s, 1664525) + 1013904223) >>> 0) / 2 ** 32); };

test("a raise is legal exactly when it has more dice, or the same count and a higher face", () => {
  fc.assert(fc.property(bidFor(10), bidFor(10), (a, b) => {
    const expected = b.count > a.count || (b.count === a.count && b.face > a.face);
    assert.equal(legalRaise(a, b, 10), expected);
    assert.equal(legalRaise(a, a, 10), false, "repeating a bid is not a raise");
  }), RUNS);
});

test("anything off the table is never legal: counts above the dice, faces outside 1..6, fractions, NaN", () => {
  fc.assert(fc.property(fc.option(bidFor(10), { nil: null }), fc.double({ noDefaultInfinity: false }), fc.double(), (prev, count, face) => {
    const total = 7;
    const ok = legalRaise(prev, { count, face }, total);
    if (ok) assert.ok(Number.isInteger(count) && Number.isInteger(face) && count >= 1 && count <= total && face >= 1 && face <= 6);
  }), RUNS);
  assert.equal(legalRaise(null, { count: 11, face: 1 }, 10), false);
  assert.equal(legalRaise(null, { count: 0, face: 3 }, 10), false);
  assert.equal(legalRaise(null, { count: 1, face: 7 }, 10), false);
});

test("raises() lists exactly the legal raises, lowest first, and is empty only for the top bid", () => {
  fc.assert(fc.property(fc.integer({ min: 2, max: 10 }).chain((t) => fc.record({ total: fc.constant(t), prev: fc.option(bidFor(t), { nil: null }) })),
    ({ total, prev }) => {
      const all = raises(prev, total);
      for (const b of all) assert.ok(legalRaise(prev, b, total));
      const brute: Bid[] = [];
      for (let c = 0; c <= total + 1; c++) for (let f = 0; f <= 7; f++) if (legalRaise(prev, { count: c, face: f }, total)) brute.push({ count: c, face: f });
      assert.deepEqual(all, brute);
      assert.ok(all.every((b, i) => i === 0 || b.count > all[i - 1].count || (b.count === all[i - 1].count && b.face > all[i - 1].face)));
      if (all.length === 0) assert.ok(prev?.count === total && prev.face === 6);
    }), RUNS);
});

test("a call resolves correctly: the bid holds iff enough of the face are showing, and exactly one side loses", () => {
  fc.assert(fc.property(table, fc.constantFrom("you", "rien" as const), ({ mine, theirs, bid }, caller) => {
    const r = resolveCall(bid, mine, theirs, caller as "you" | "rien");
    const real = [...mine, ...theirs].filter((d) => d === bid.face).length;
    assert.equal(r.found, real);
    assert.equal(r.holds, real >= bid.count);
    // the caller loses when the bid holds; the bidder (the other side) loses when it does not
    assert.equal(r.loser, r.holds ? caller : caller === "you" ? "rien" : "you");
  }), RUNS);
});

test("ones are not wild", () => {
  assert.equal(resolveCall({ count: 2, face: 4 }, [1, 1, 4], [1], "you").holds, false);
  assert.equal(tally([1, 4, 4], 1), 1);
});

test("dice counts never go below zero", () => {
  fc.assert(fc.property(fc.integer({ min: -3, max: 10 }), (n) => assert.ok(loseDie(n) >= 0)), RUNS);
  assert.equal(loseDie(0), 0);
});

test("the tail probability is a probability and falls as more dice are needed", () => {
  fc.assert(fc.property(fc.integer({ min: 0, max: 10 }), fc.integer({ min: -2, max: 12 }), (n, k) => {
    const p = tail(n, k);
    assert.ok(p >= 0 && p <= 1 + 1e-9);
    assert.ok(tail(n, k + 1) <= p + 1e-9);
  }), RUNS);
  assert.ok(Math.abs(tail(5, 1) - (1 - (5 / 6) ** 5)) < 1e-9);
});

const legalDecision = (d: Decision, prev: Bid | null, total: number) =>
  d.call ? prev !== null : legalRaise(prev, d.bid, total);

test("the plain opponent always plays a legal move (a call only when there is a bid to call)", () => {
  fc.assert(fc.property(dice(1, 5), dice(1, 5), fc.option(fc.integer({ min: 1, max: 6 }), { nil: null }), fc.integer(), fc.boolean(),
    (own, other, f, seed, noCall) => {
      const total = own.length + other.length;
      const prev = f === null ? null : { count: 1 + (seed >>> 0) % total, face: f };
      const forced = !!prev && noCall && raises(prev, total).length === 0;
      if (forced) return;  // callers never forbid the only legal move
      const d = plainDecision(own, total, prev, rng(seed), noCall && !!prev);
      assert.ok(legalDecision(d, prev, total));
      if (noCall && prev) assert.equal(d.call, false);
    }), RUNS);
});

test("the plain opponent calls a bid that cannot be true and does not call one it holds itself", () => {
  assert.deepEqual(plainDecision([2, 3], 4, { count: 4, face: 6 }, () => 0.5), { call: true });  // 2 unseen dice cannot make four sixes
  const d = plainDecision([6, 6, 6], 6, { count: 2, face: 6 }, () => 0.5);
  assert.equal(d.call, false);
  assert.equal(holdProb({ count: 2, face: 6 }, [6, 6, 6], 3), 1);
});

test("legality holds for ARBITRARY model answers: junk is ignored, an illegal raise falls back to a legal move", () => {
  fc.assert(fc.property(table, fc.anything(), fc.boolean(), fc.option(fc.record({ count: fc.integer({ min: -2, max: 14 }), face: fc.integer({ min: -2, max: 9 }) }),
    { nil: null }), (t, junk, usePrev, answer) => {
      const prev = usePrev ? t.bid : null;
      for (const model of [junk, answer, { call: true }, { call: "yes" }, { count: "3", face: "4" }, { count: 2.5, face: 3 }, null, undefined]) {
        for (const peek of [null, t.mine]) {
          const d = decide(t.theirs, t.total, prev, model, peek, rng(t.seed));
          assert.ok(legalDecision(d, prev, t.total), JSON.stringify({ model, d, prev }));
        }
      }
    }), { numRuns: 500 });
});

test("a model raise that is legal is used as given; an illegal one is not", () => {
  assert.deepEqual(fromModel({ count: 3, face: 4 }, { count: 2, face: 6 }, 10), { call: false, bid: { count: 3, face: 4 } });
  assert.equal(fromModel({ count: 2, face: 5 }, { count: 2, face: 6 }, 10), null);
  assert.equal(fromModel({ count: 11, face: 5 }, null, 10), null);
  assert.equal(fromModel({ call: true }, null, 10), null, "nothing to call on the opening move");
});

test("the peek calls exactly the false bids and never a true one", () => {
  fc.assert(fc.property(table, ({ mine, theirs, bid, total, seed }) => {
    const d = decide(theirs, total, bid, { call: true }, mine, rng(seed));
    const holds = resolveCall(bid, mine, theirs, "rien").holds;
    if (!holds) assert.equal(d.call, true);
    else if (raises(bid, total).length) assert.equal(d.call, false);
  }), RUNS);
});

// Whole games: Rien (with or without the peek) against a player who raises or calls at random. Every call costs a die, so a game
// always ends; dice never go negative; and the winner is whoever still has dice.
function playGame(seed: number, peek: boolean, honest = false): { you: number; rien: number; calls: number } {
  const rand = rng(seed);
  let you = START_DICE, rien = START_DICE, calls = 0, opener: "you" | "rien" = rand() < 0.5 ? "you" : "rien";
  while (you > 0 && rien > 0) {
    const mine = roll(you, rand), theirs = roll(rien, rand), total = you + rien;
    let prev: Bid | null = null, turn = opener, steps = 0;
    for (;;) {
      assert.ok(++steps <= 6 * total + 2, "a round must end: bids only go up");
      let call: boolean, bid: Bid | null = null;
      if (turn === "you") {
        const opts = raises(prev, total);
        // honest: raise only to what your own dice already make true; call when you cannot
        const truthful = opts.filter((b) => tally(mine, b.face) >= b.count);
        const pool = honest ? truthful : opts;
        call = !!prev && (pool.length === 0 || (!honest && rand() < 0.3));
        if (!call) bid = pool[Math.floor(rand() * pool.length)];
      } else {
        const d = decide(theirs, total, prev, null, peek ? mine : null, rand);
        call = d.call;
        if (!d.call) bid = d.bid;
      }
      if (call) {
        const r = resolveCall(prev as Bid, mine, theirs, turn);
        if (r.loser === "you") you = loseDie(you); else rien = loseDie(rien);
        calls += 1;
        opener = r.loser;
        break;
      }
      assert.ok(legalRaise(prev, bid as Bid, total));
      prev = bid;
      turn = turn === "you" ? "rien" : "you";
    }
    assert.ok(you >= 0 && rien >= 0);
  }
  return { you, rien, calls };
}

test("a whole game always ends, with at most one call per die and nobody below zero dice", () => {
  fc.assert(fc.property(fc.integer(), fc.boolean(), (seed, peek) => {
    const r = playGame(seed, peek);
    assert.ok(r.calls <= 2 * START_DICE - 1 + 1 && r.calls >= START_DICE, `${r.calls} calls`);  // 5 to 10 dice lost in all
    assert.ok((r.you === 0) !== (r.rien === 0), "exactly one side is out");
    assert.equal(START_DICE * 2 - (START_DICE - r.you) - (START_DICE - r.rien), r.you + r.rien);
  }), { numRuns: 200 });
});

test("always winnable: even with the peek every time, a player who only bids what their own dice make true takes all Rien's dice sometimes", () => {
  let wins = 0;
  for (let seed = 1; seed <= 400; seed++) if (playGame(seed, true, true).rien === 0) wins += 1;
  assert.ok(wins > 0, "the peek must not make the game unwinnable");
});
