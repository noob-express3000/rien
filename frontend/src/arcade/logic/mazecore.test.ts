// Property-based tests (fast-check) for the maze rules. Run: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import fc from "fast-check";
import { carveMaze, seeded, shortestPath, type Cell, type Grid } from "./mazecore.ts";

const odd = fc.integer({ min: 2, max: 20 }).map((n) => n * 2 + 1);  // 5..41
const dims = fc.record({ W: odd, H: odd, seed: fc.integer() });
const RUNS = { numRuns: 200 };

const startOf = (): Cell => ({ x: 1, y: 1 });
const exitOf = (g: Grid): Cell => ({ x: g[0].length - 2, y: g.length - 2 });
const border = (g: Grid) => g.every((row, y) => row.every((v, x) => (x > 0 && y > 0 && x < row.length - 1 && y < g.length - 1) || v === 1));
const adjacent = (a: readonly [number, number], b: readonly [number, number]) => Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) === 1;

test("every carved maze is solvable and keeps its border", () => {
  fc.assert(fc.property(dims, ({ W, H, seed }) => {
    const g = carveMaze(W, H, seeded(seed));
    assert.equal(g.length, H);
    assert.ok(g.every((r) => r.length === W));
    assert.ok(border(g), "border must stay wall");
    assert.ok(shortestPath(g, startOf(), exitOf(g)), "start must reach exit");
  }), RUNS);
});

test("a shortest path is contiguous, starts and ends where asked, and only crosses open cells", () => {
  fc.assert(fc.property(dims, ({ W, H, seed }) => {
    const g = carveMaze(W, H, seeded(seed));
    const p = shortestPath(g, startOf(), exitOf(g));
    assert.ok(p);
    assert.deepEqual(p[0], [1, 1]);
    assert.deepEqual(p[p.length - 1], [W - 2, H - 2]);
    assert.ok(p.every(([x, y]) => g[y][x] === 0));
    assert.ok(p.every((c, i) => i === 0 || adjacent(p[i - 1], c)));
  }), RUNS);
});
