// Property-based tests (fast-check) for evil battleship. Run: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import fc from "fast-check";
import { FLEET, N, SHOT_LIMIT, newBoard, shoot, won, type Board } from "./battleship.ts";

const RUNS = { numRuns: 150 };
const lcg = (seed: number) => { let s = seed >>> 0; return () => ((s = (Math.imul(s, 1664525) + 1013904223) >>> 0) / 2 ** 32); };
const cells = fc.array(fc.integer({ min: 0, max: N * N - 1 }), { minLength: 1, maxLength: 90 });
const bits = fc.array(fc.boolean(), { minLength: 90, maxLength: 90 });

interface Clue { cell: number; hit: boolean }

/** The fleet must agree with every clue shown so far: results, sunk ships (fixed), and no hidden fully-hit ship. */
function consistent(b: Board, clues: Clue[], sunkLog: number[][]): void {
  const occupied = new Set(b.ships.flatMap((s) => s.cells));
  assert.equal(occupied.size, FLEET.reduce((a, c) => a + c, 0), "ships must not overlap or leave the grid");
  assert.ok(b.ships.every((s, i) => s.size === FLEET[i] && s.cells.every((c) => c >= 0 && c < N * N)));
  for (const { cell, hit } of clues) assert.equal(occupied.has(cell), hit, `shot ${cell} must still read ${hit ? "hit" : "miss"}`);
  for (const cs of sunkLog) assert.ok(b.ships.some((s) => s.sunk && s.cells.length === cs.length && s.cells.every((c, i) => c === cs[i])), "a sunk ship never moves");
  for (const s of b.ships) assert.equal(s.cells.every((c) => b.shots.has(c)), s.sunk, "sunk exactly when fully hit");
}

test("after any shots and any cheat decisions, the fleet matches every clue shown", () => {
  fc.assert(fc.property(fc.integer(), cells, bits, (seed, shots, cheats) => {
    const rnd = lcg(seed), b = newBoard(rnd);
    const clues: Clue[] = [], sunkLog: number[][] = [];
    shots.forEach((cell, i) => {
      const r = shoot(b, cell, () => cheats[i], rnd);
      if (!r.repeat) clues.push({ cell, hit: r.hit });
      if (r.sunk) sunkLog.push([...r.sunk.cells]);
      consistent(b, clues, sunkLog);
    });
  }), RUNS);
});

test("always-cheating never contradicts itself over a whole game", () => {
  fc.assert(fc.property(fc.integer(), fc.shuffledSubarray(Array.from({ length: N * N }, (_, i) => i), { minLength: N * N, maxLength: N * N }), (seed, order) => {
    const rnd = lcg(seed), b = newBoard(rnd), clues: Clue[] = [], sunkLog: number[][] = [];
    for (const cell of order) {
      const r = shoot(b, cell, () => true, rnd);
      clues.push({ cell, hit: r.hit });
      if (r.sunk) sunkLog.push([...r.sunk.cells]);
      consistent(b, clues, sunkLog);
      if (won(b)) break;
    }
    assert.ok(won(b), "shooting every cell sinks the fleet (termination)");
  }), { numRuns: 60 });
});

test("at odds 0 it is fair: the fleet never moves", () => {
  fc.assert(fc.property(fc.integer(), cells, (seed, shots) => {
    const rnd = lcg(seed), b = newBoard(rnd), before = JSON.stringify(b.ships.map((s) => s.cells));
    for (const c of shots) assert.equal(shoot(b, c, () => false, rnd).moved, false);
    assert.equal(JSON.stringify(b.ships.map((s) => s.cells)), before);
  }), RUNS);
});

test("a cheating Rien can still be beaten within the shot limit by a sensible hunter (the cheat is capped by the clues)", () => {
  // Hunt on a checkerboard, then probe around hits. Even with Rien cheating on every shot, 56 shots are enough.
  let worst = 0;
  for (let seed = 1; seed <= 150; seed++) {
    const rnd = lcg(seed), b = newBoard(rnd);
    const order = shuffleSeeded([...Array(N * N).keys()].filter((c) => ((c % N) + Math.floor(c / N)) % 2 === 0), rnd);
    let n = 0;
    const fire = (c: number) => { if (b.shots.has(c) || c < 0 || c >= N * N) return; n++; shoot(b, c, () => true, rnd); };
    const around = (c: number) => [c - 1, c + 1, c - N, c + N].filter((d) => d >= 0 && d < N * N && Math.abs((d % N) - (c % N)) <= 1);
    for (const c of order) {
      if (won(b)) break;
      fire(c);
      for (let more = true; more && !won(b);) {  // finish any open hit: probe neighbours of unsunk hits
        more = false;
        for (const [h, hit] of b.shots) if (hit && !b.ships.find((s) => s.sunk && s.cells.includes(h))) for (const d of around(h)) if (!b.shots.has(d)) { fire(d); more = true; }
      }
    }
    assert.ok(won(b));
    worst = Math.max(worst, n);
  }
  console.log(`  worst shots for a checkerboard hunter against an always-cheating Rien: ${worst}`);
  assert.ok(worst <= SHOT_LIMIT, `needed ${worst}`);
});

function shuffleSeeded<T>(a: T[], rnd: () => number): T[] {
  for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}

test("the placement search stays fast on a phone: under 25 ms a shot, worst case", () => {
  let worst = 0, total = 0, count = 0;
  for (let seed = 1; seed <= 40; seed++) {
    const rnd = lcg(seed), b = newBoard(rnd);
    for (const c of shuffleSeeded([...Array(N * N).keys()], rnd)) {
      if (won(b)) break;
      const t = performance.now();
      shoot(b, c, () => true, rnd);
      const d = performance.now() - t;
      worst = Math.max(worst, d); total += d; count++;
    }
  }
  console.log(`  battleship search: mean ${(total / count).toFixed(2)} ms, worst ${worst.toFixed(2)} ms over ${count} shots`);
  assert.ok(worst < 25, `worst ${worst} ms`);
});
