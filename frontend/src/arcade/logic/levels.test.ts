// Levels for the twelve cheating games: the cheating never fades, each level is harder, and every level stays winnable.
// The simulation is seeded, so these rates are the same on every run. Run: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import fc from "fast-check";
import { SIMS, levelRates } from "./arcadesim.ts";
import { AHEAD, CAP, LEVEL_COUNT, MAX_LEAD, ODDS, RULES, cleared, nextLevel, odds, oddsFrom, parseProgress } from "./levels.ts";

const GAMES = ["rps", "poker", "splitsteal", "liarsdice", "battleship", "codebreaker", "hangman", "cancel", "auction", "donttap", "riensays", "mimic"];

test("every cheating game has five levels of odds and rules, and a simulated player", () => {
  for (const g of GAMES) {
    assert.equal(ODDS[g]?.length, LEVEL_COUNT, `${g}: odds`);
    assert.equal(RULES[g]?.length, LEVEL_COUNT, `${g}: rules`);
    assert.ok(SIMS[g], `${g}: simulation`);
  }
  assert.equal(ODDS.maze, undefined, "the maze does not cheat");
});

test("a later level never cheats less, and no odds pass the cap", () => {
  for (const g of GAMES) {
    ODDS[g].forEach((o, i) => {
      assert.ok(o >= 0 && o <= CAP, `${g} L${i + 1}: ${o}`);
      if (i) assert.ok(o >= ODDS[g][i - 1], `${g} L${i + 1} cheats less than L${i}`);
    });
  }
});

test("being ahead only ever adds cheating, a step at a time, up to the cap; being behind never removes any", () => {
  fc.assert(fc.property(fc.double({ min: 0, max: 1, noNaN: true }), fc.integer({ min: -20, max: 20 }), (base, lead) => {
    const o = oddsFrom(base, lead);
    assert.ok(o >= Math.min(CAP, base) - 1e-12, "never below the level's own rate");
    assert.ok(o <= CAP);
    if (lead <= 0) assert.equal(o, Math.min(CAP, base));
    assert.ok(o <= Math.min(CAP, base + AHEAD * MAX_LEAD) + 1e-12);
    assert.ok(oddsFrom(base, lead + 1) >= o, "more ahead, more cheating");
  }));
  assert.equal(odds("maze", 2, 3), 0);
});

test("measured: each level is at least as hard as the one before, level 5 is harder than level 1, and every level can be won", () => {
  for (const g of GAMES) {
    const r = levelRates(g, 120);
    console.log(`  ${g.padEnd(12)} ${r.map((x, i) => `L${i + 1} ${(x * 100).toFixed(0)}%`).join("  ")}`);
    r.forEach((x, i) => {
      assert.ok(x >= 0.03, `${g} L${i + 1} is practically unwinnable: ${x}`);
      if (i) assert.ok(x <= r[i - 1] + 0.05, `${g} L${i + 1} (${x}) is easier than L${i} (${r[i - 1]})`);
    });
    assert.ok(r[LEVEL_COUNT - 1] < r[0], `${g}: level 5 is not harder than level 1`);
  }
});

test("progress: clearing a level unlocks the next, never goes back, and junk in storage is ignored", () => {
  let p = parseProgress(null);
  assert.equal(nextLevel(p, "rps"), 0);
  p = cleared(p, "rps", 0);
  assert.equal(nextLevel(p, "rps"), 1);
  p = cleared(p, "rps", 0);  // replaying level 1 does not lose level 2
  assert.equal(nextLevel(p, "rps"), 1);
  for (let i = 0; i < 9; i++) p = cleared(p, "rps", i);
  assert.equal(p.rps, LEVEL_COUNT, "never past five");
  assert.equal(nextLevel(p, "rps"), LEVEL_COUNT - 1, "after the last level, the last level is offered");
  for (const junk of ["", "[", "null", "[1,2]", '{"rps":"x","poker":-4,"mimic":99}']) {
    const q = parseProgress(junk);
    assert.ok(Object.values(q).every((n) => n >= 0 && n <= LEVEL_COUNT));
  }
  assert.deepEqual(parseProgress('{"rps":"x","poker":-4,"mimic":99}'), { poker: 0, mimic: LEVEL_COUNT });
});
