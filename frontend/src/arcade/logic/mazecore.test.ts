// Property-based tests (fast-check) for the maze rules. Run: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import fc from "fast-check";
import { carveMaze, deadEnds, placeShards, seeded, shiftCandidates, shiftWalls, shortestPath, type Cell, type Grid } from "./mazecore.ts";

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

test("no sequence of shifts ever seals the exit, closes the player's cell or the exit, or breaks the border", () => {
  fc.assert(fc.property(dims, fc.integer({ min: 1, max: 80 }), fc.integer(), ({ W, H, seed }, shifts, walkSeed) => {
    const rnd = seeded(seed ^ walkSeed);
    const g = carveMaze(W, H, seeded(seed));
    const exit = exitOf(g);
    let me: Cell = startOf();
    for (let i = 0; i < shifts; i++) {
      const before = shortestPath(g, me, exit);
      assert.ok(before, "a route exists before the shift");
      const s = shiftWalls(g, me, exit, rnd);
      assert.ok(border(g), "border must stay wall");
      assert.equal(g[exit.y][exit.x], 0, "exit stays open");
      assert.equal(g[me.y][me.x], 0, "player's cell stays open");
      assert.ok(shortestPath(g, me, exit), "a route exists after the shift");
      if (s.closed) assert.equal(g[s.closed[1]][s.closed[0]], 1);
      if (s.opened) assert.equal(g[s.opened[1]][s.opened[0]], 0);
      // the player walks a few steps along the route, wherever it now goes
      const p = shortestPath(g, me, exit)!;
      const n = Math.floor(rnd() * 4);
      if (p.length > n) me = { x: p[n][0], y: p[n][1] };
    }
  }), RUNS);
});

test("whatever the game model picks, even nonsense, a shift keeps every guarantee", () => {
  const pickArb = fc.oneof(fc.constant(null), fc.integer({ min: -5, max: 10 }), fc.double({ noNaN: false }));
  fc.assert(fc.property(dims, fc.array(pickArb, { minLength: 1, maxLength: 60 }), ({ W, H, seed }, picks) => {
    const rnd = seeded(seed);
    const g = carveMaze(W, H, seeded(seed + 7));
    const exit = exitOf(g);
    let me: Cell = startOf();
    for (const pick of picks) {
      const cands = shiftCandidates(g, me, exit);
      assert.ok(cands.every((c) => c >= 3) && cands.length <= 3);
      shiftWalls(g, me, exit, rnd, pick as number | null);
      assert.ok(border(g));
      assert.equal(g[exit.y][exit.x], 0);
      assert.equal(g[me.y][me.x], 0);
      const p = shortestPath(g, me, exit);
      assert.ok(p, "a route exists after a model-picked shift");
      if (p.length > 1) me = { x: p[1][0], y: p[1][1] };
    }
  }), RUNS);
});

test("shards sit on reachable dead ends, apart from the start and the exit", () => {
  fc.assert(fc.property(dims, fc.integer({ min: 1, max: 5 }), ({ W, H, seed }, n) => {
    const g = carveMaze(W, H, seeded(seed));
    const shards = placeShards(g, startOf(), exitOf(g), n, seeded(seed + 3));
    const ends = deadEnds(g, startOf(), [startOf(), exitOf(g)]);
    assert.equal(shards.length, Math.min(n, ends.length));
    assert.equal(new Set(shards.map((c) => `${c.x},${c.y}`)).size, shards.length);
    for (const c of shards) {
      assert.equal(g[c.y][c.x], 0);
      assert.ok(shortestPath(g, startOf(), c));
      assert.ok(!(c.x === 1 && c.y === 1) && !(c.x === exitOf(g).x && c.y === exitOf(g).y));
    }
  }), RUNS);
});

test("no sequence of shifts ever cuts the player off from a shard they still need", () => {
  fc.assert(fc.property(dims, fc.integer({ min: 1, max: 60 }), fc.array(fc.oneof(fc.constant(null), fc.integer({ min: -2, max: 5 })),
    { minLength: 1, maxLength: 60 }), ({ W, H, seed }, steps, picks) => {
    const rnd = seeded(seed);
    const g = carveMaze(W, H, seeded(seed + 1));
    const exit = exitOf(g);
    let me: Cell = startOf();
    const left = placeShards(g, me, exit, 3, seeded(seed + 2));
    for (let i = 0; i < steps; i++) {
      shiftWalls(g, me, exit, rnd, picks[i % picks.length], left);
      assert.ok(border(g));
      assert.equal(g[me.y][me.x], 0);
      assert.ok(shortestPath(g, me, exit), "the exit stays reachable");
      for (const k of left) {
        assert.equal(g[k.y][k.x], 0, "a shard cell is never walled in");
        assert.ok(shortestPath(g, me, k), "every remaining shard stays reachable");
      }
      // walk toward the nearest shard (or the exit), collecting on arrival
      const target = left[0] ?? exit;
      const p = shortestPath(g, me, target)!;
      if (p.length > 1) me = { x: p[1][0], y: p[1][1] };
      const got = left.findIndex((k) => k.x === me.x && k.y === me.y);
      if (got >= 0) left.splice(got, 1);
    }
  }), RUNS);
});

test("walking the route always ends at the exit, however the walls move", () => {
  fc.assert(fc.property(dims, ({ W, H, seed }) => {
    const rnd = seeded(seed);
    const g = carveMaze(W, H, seeded(seed + 1));
    const exit = exitOf(g);
    let me: Cell = startOf();
    for (let moves = 0; moves < W * H * 4; moves++) {
      if (me.x === exit.x && me.y === exit.y) return;
      if (moves % 5 === 4) shiftWalls(g, me, exit, rnd);
      const p = shortestPath(g, me, exit);
      assert.ok(p && p.length > 1);
      me = { x: p[1][0], y: p[1][1] };
    }
    assert.fail("never reached the exit");
  }), { numRuns: 100 });
});
