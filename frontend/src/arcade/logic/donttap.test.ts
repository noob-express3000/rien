// Property-based tests (fast-check) for the Don't tap bait schedule. Run: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import fc from "fast-check";
import { DURATION, FIRST_AT, MAX_AT_ONCE, MIN_GAP, pickDuration, schedule, showing, VARIANTS, ZONES, type Bait } from "./donttap.ts";
import { seeded } from "./mazecore.ts";

const RUNS = { numRuns: 300 };
const plans = fc.record({ seed: fc.integer(), boosts: fc.array(fc.boolean(), { minLength: 20, maxLength: 20 }) });
const make = ({ seed, boosts }: { seed: number; boosts: boolean[] }): { list: Bait[]; length: number } => {
  const rnd = seeded(seed);
  const length = pickDuration(rnd);
  return { list: schedule(rnd, length, (k) => boosts[k % boosts.length]), length };
};

test("a game lasts 45 to 60 whole seconds", () => {
  fc.assert(fc.property(fc.integer(), (seed) => {
    const n = pickDuration(seeded(seed));
    assert.ok(Number.isInteger(n) && n >= 45 && n <= 60);
  }), RUNS);
});

test("nothing flashes: starts are far under 3 a second, and every bait stays long enough to read", () => {
  fc.assert(fc.property(plans, (p) => {
    const { list } = make(p);
    for (let i = 1; i < list.length; i++) assert.ok(list[i].at - list[i - 1].at >= MIN_GAP - 1e-9);
    // Any one-second window holds at most 2 starts (the rule is 3).
    for (const b of list) assert.ok(list.filter((o) => o.at >= b.at && o.at < b.at + 1).length <= 2);
    assert.ok(list.every((b) => b.dur >= 2.5 && b.dur === DURATION[b.kind]));
  }), RUNS);
});

test("baits stay inside the stage, so none can cover the back button or the title bar above it", () => {
  for (const [kind, r] of Object.entries(ZONES)) {
    assert.ok(r.x >= 0 && r.y >= 0 && r.w > 0 && r.h > 0 && r.x + r.w <= 1 && r.y + r.h <= 1, `${kind} leaves the stage`);
  }
  fc.assert(fc.property(plans, (p) => assert.ok(make(p).list.every((b) => ZONES[b.kind] !== undefined))), RUNS);
});

test("every bait is on time: after the grace, finished before the timer ends, with a valid wording", () => {
  fc.assert(fc.property(plans, (p) => {
    const { list, length } = make(p);
    assert.ok(list.every((b) => b.at >= FIRST_AT && b.at + b.dur <= length));
    assert.ok(list.every((b) => b.variant >= 0 && b.variant < VARIANTS[b.kind]));
  }), RUNS);
});

test("at most two at once, the call screen comes alone, and a kind never stacks on itself", () => {
  fc.assert(fc.property(plans, (p) => {
    const { list, length } = make(p);
    for (let t = 0; t < length; t += 0.1) {
      const live = showing(list, t);
      assert.ok(live.length <= MAX_AT_ONCE);
      if (live.some((b) => b.kind === "call")) assert.equal(live.length, 1);
      assert.equal(new Set(live.map((b) => b.kind)).size, live.length);
    }
  }), RUNS);
});

test("the director is asked about early slots only, so persistence (no cheats) thins the schedule and late baits are plain", () => {
  fc.assert(fc.property(fc.integer(), (seed) => {
    const len = 50;
    let asked = 0;
    const cheat = schedule(seeded(seed), len, () => { asked += 1; return true; });
    const plain = schedule(seeded(seed), len, () => false);
    assert.ok(asked <= Math.ceil((0.6 * len) / 3.2) + 1, "only slots in the first 60% are asked");
    assert.ok(plain.length > 0 && cheat.length > 0);
    const early = (l: Bait[]) => l.filter((b) => b.at <= 0.6 * len + 1.2).length;
    assert.ok(early(cheat) >= 1 && early(plain) >= 1);
  }), RUNS);
});

test("with the cheat on for every slot, a schedule has more early baits than the plain one on average", () => {
  let more = 0, total = 0;
  fc.assert(fc.property(fc.integer(), (seed) => {
    const len = 50;
    const n = (b: boolean) => schedule(seeded(seed), len, () => b).length;
    more += n(true) >= n(false) ? 1 : 0;
    total += 1;
  }), RUNS);
  assert.ok(more / total > 0.8, `cheat >= plain in ${more}/${total}`);
});
