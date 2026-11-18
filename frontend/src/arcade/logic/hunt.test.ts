// Tests for the hunted maze (spec .kiro/specs/hunted-maze). The hunters must be fair (R4), the walls must shift fairly (R3), there
// is one door (R1), and every level stays winnable for a careful player (R6). Run: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import fc from "fast-check";
import { LEVELS, RULES, VEC, act, drain, exitBearing, fire, inLine, newWorld, perceive, step, tick, turn, type World } from "./hunt.ts";
import { winRates } from "./huntsim.ts";
import { applyShift, braid, carveMaze, carveRooms, distances, planShift, seeded, type Cell } from "./mazecore.ts";

const level = fc.integer({ min: 0, max: LEVELS.length - 1 });
const seed = fc.integer();
const RUNS = { numRuns: 60 };
const W = (w: World) => w.g[0].length;
const reach = (w: World, a: Cell, b: Cell) => distances(w.g, a)[b.y * W(w) + b.x] >= 0;
const borderOpenings = (w: World) => {
  const n = w.g.length, m = W(w), out: Cell[] = [];
  for (let y = 0; y < n; y++) for (let x = 0; x < m; x++) if ((x === 0 || y === 0 || x === m - 1 || y === n - 1) && w.g[y][x] === 0) out.push({ x, y });
  return out;
};

test("each level has exactly one way out: a door in the outer wall that you can reach", () => {
  fc.assert(fc.property(level, seed, (lv, s) => {
    const w = newWorld(lv, seeded(s));
    const doors = borderOpenings(w);
    assert.equal(doors.length, 1);
    assert.deepEqual(doors[0], w.exit);
    assert.ok(reach(w, w.me, w.exit));
    assert.equal(w.g.length, LEVELS[lv].size);
    const n = LEVELS[lv].size;
    assert.ok(Math.abs(w.exit.x - w.me.x) + Math.abs(w.exit.y - w.me.y) >= n - 2, "the door is on the far side");
  }), RUNS);
});

test("loops and rooms keep the maze connected and the border whole", () => {
  fc.assert(fc.property(fc.integer({ min: 5, max: 20 }), seed, (n, s) => {
    const size = n * 2 + 1, rnd = seeded(s);
    const g = carveMaze(size, size, rnd);
    braid(g, 0.5, rnd);
    carveRooms(g, 4, rnd, [{ x: 1, y: 1 }]);
    const d = distances(g, { x: 1, y: 1 });
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
      if (x === 0 || y === 0 || x === size - 1 || y === size - 1) assert.equal(g[y][x], 1, "border stays wall");
      else if (g[y][x] === 0) assert.ok(d[y * size + x] >= 0, "every open cell is reachable");
    }
  }), RUNS);
});

test("a shift never seals you off from the door, never closes an occupied cell, never touches the border", () => {
  fc.assert(fc.property(level, seed, fc.integer({ min: 1, max: 12 }), (lv, s, rounds) => {
    const w = newWorld(lv, seeded(s));
    const rnd = seeded(s ^ 0x5eed);
    for (let i = 0; i < rounds; i++) {
      const plan = planShift(w.g, LEVELS[lv].shiftN, rnd, [w.exit]);
      const people = w.hunters.filter((h) => h.alive);
      const done = applyShift(w.g, plan, w.me, w.exit, people);
      assert.ok(reach(w, w.me, w.exit), "you can always reach the door");
      assert.equal(borderOpenings(w).length, 1, "the border keeps its one door");
      for (const c of [w.me, ...people]) assert.equal(w.g[c.y][c.x], 0, "nobody is walled in where they stand");
      const planned = new Set([...plan.close, ...plan.open].map(([x, y]) => `${x},${y}`));
      for (const [x, y] of [...done.close, ...done.open]) assert.ok(planned.has(`${x},${y}`), "only announced cells change");
      // you wander a little between shifts
      const d = distances(w.g, w.exit), here = d[w.me.y * W(w) + w.me.x];
      if (here <= 1) continue;  // at (or beside) the door: stay inside for the next shift
      const next = VEC.map(([dx, dy]) => ({ x: w.me.x + dx, y: w.me.y + dy })).find((c) => d[c.y * W(w) + c.x] === here - 1);
      if (next) { w.me.x = next.x; w.me.y = next.y; }
    }
  }), RUNS);
});

test("the walls announce a shift before it happens, and change only what they announced", () => {
  fc.assert(fc.property(level, seed, (lv, s) => {
    const w = newWorld(lv, seeded(s));
    w.hunters.forEach((h) => { h.alive = false; h.respawnAt = Infinity; });  // just the walls
    let warned = new Set<string>(), sawWarn = false, sawShift = false;
    while (w.t < LEVELS[lv].shiftMs * 2 + 100) {
      tick(w, 50);
      for (const e of drain(w)) {
        if (e.k === "warn") { warned = new Set(e.cells.map(([x, y]) => `${x},${y}`)); sawWarn = true; assert.ok(w.t <= w.nextShift - RULES.warnMs + 50); }
        if (e.k === "shift") { sawShift = true; for (const [x, y] of e.changed) assert.ok(warned.has(`${x},${y}`)); }
      }
    }
    assert.ok(sawWarn);
    assert.ok(sawShift || warned.size === 0);
  }), { numRuns: 30 });
});

test("fair hunters: where you are does not change what they do, unless they perceive you", () => {
  fc.assert(fc.property(level, seed, fc.integer({ min: 0, max: 10_000 }), (lv, s, pick) => {
    const a = newWorld(lv, seeded(s)), b = newWorld(lv, seeded(s));
    // two hiding places, far from every hunter and out of their sight
    const hides: Cell[] = [];
    for (let y = 1; y < a.g.length - 1; y++) for (let x = 1; x < W(a) - 1; x++) {
      if (a.g[y][x] !== 0) continue;
      const c = { x, y };
      if (a.hunters.every((h) => !inLine(a.g, h, c, RULES.sight) && Math.abs(h.x - x) + Math.abs(h.y - y) > 3)) hides.push(c);
    }
    fc.pre(hides.length >= 2);
    const p1 = hides[pick % hides.length], p2 = hides[(pick * 7 + 1) % hides.length];
    fc.pre(p1.x !== p2.x || p1.y !== p2.y);
    Object.assign(a.me, p1); Object.assign(b.me, p2);
    for (let i = 0; i < 40; i++) {
      // stop comparing as soon as either player could be perceived (or bumped into): from then on they may differ
      const exposed = (w: World) => w.hunters.some((h) => h.alive && (perceive(w, h) !== null || Math.abs(h.x - w.me.x) + Math.abs(h.y - w.me.y) <= 1));
      if (exposed(a) || exposed(b)) break;
      a.t += 50; b.t += 50;
      for (let k = 0; k < a.hunters.length; k++) {
        const ha = a.hunters[k], hb = b.hunters[k];
        if (!ha.alive || a.t < ha.readyAt) continue;
        act(a, ha, perceive(a, ha)); act(b, hb, perceive(b, hb));
        assert.deepEqual({ x: ha.x, y: ha.y, goal: ha.goal }, { x: hb.x, y: hb.y, goal: hb.goal }, "a hunter acted on something it did not perceive");
      }
      assert.deepEqual(a.known, b.known);
    }
  }), RUNS);
});

test("hunters stay on open floor, never share a cell, never stand on you, and only hit you along a clear line", () => {
  fc.assert(fc.property(level, seed, fc.array(fc.integer({ min: 0, max: 4 }), { minLength: 50, maxLength: 300 }), (lv, s, moves) => {
    const w = newWorld(lv, seeded(s));
    for (const m of moves) {
      if (w.over) break;
      if (m === 0) step(w); else if (m === 1) turn(w, 1); else if (m === 2) turn(w, -1); else if (m === 3) fire(w); else step(w, true);
      const hpBefore = w.me.hp;
      tick(w, 100);
      const evs = drain(w);
      const alive = w.hunters.filter((h) => h.alive);
      for (const h of alive) {
        assert.equal(w.g[h.y][h.x], 0, "a hunter is inside a wall");
        assert.ok(!(h.x === w.me.x && h.y === w.me.y), "a hunter is on your cell");
      }
      assert.equal(new Set(alive.map((h) => `${h.x},${h.y}`)).size, alive.length, "two hunters share a cell");
      const hits = evs.filter((e) => e.k === "fire" && e.hit);
      assert.equal(hpBefore - w.me.hp, hits.length, "health only drops from a hit");
      for (const e of hits) {
        const h = w.hunters.find((x) => e.k === "fire" && x.id === e.id)!;
        assert.ok(inLine(w.g, h, w.me, RULES.sight), "hit without a clear line");
      }
    }
  }), { numRuns: 40 });
});

test("your shot hits the first hunter in the line you face, and not through walls", () => {
  fc.assert(fc.property(level, seed, (lv, s) => {
    const w = newWorld(lv, seeded(s));
    const h = w.hunters[0];
    const [dx, dy] = VEC[w.me.face];
    // put the hunter two cells ahead if that is open floor in a straight line, else check it is not hit
    const c = { x: w.me.x + 2 * dx, y: w.me.y + 2 * dy };
    const clear = w.g[w.me.y + dy]?.[w.me.x + dx] === 0 && w.g[c.y]?.[c.x] === 0;
    h.x = clear ? c.x : w.me.x + 5; h.y = clear ? c.y : w.me.y + 5;
    const before = h.hp;
    fire(w);
    const hitLine = clear;
    assert.equal(h.hp, hitLine ? before - 1 : before);
    assert.equal(fire(w), false, "the gun needs its cooldown");
  }), RUNS);
});

test("the door bearing points the right way", () => {
  const w = newWorld(0, seeded(3));
  w.me.x = w.exit.x; w.me.y = w.exit.y + 5;
  w.me.face = 0;  // north, toward the door
  assert.ok(Math.abs(exitBearing(w).angle) < 1e-9);
  w.me.face = 1;  // east: the door is to your left
  assert.ok(Math.abs(exitBearing(w).angle + Math.PI / 2) < 1e-9);
});

test("every level can be won by a careful player, and each is harder than the last", () => {
  const r = winRates(40);
  assert.ok(r[0].rate >= 0.35, `level 1 too hard: ${r[0].rate}`);
  assert.ok(r[1].rate >= 0.15, `level 2 too hard: ${r[1].rate}`);
  assert.ok(r[2].rate >= 0.05, `level 3 too hard: ${r[2].rate}`);
  assert.ok(r[0].rate > r[2].rate, "level 3 should be harder than level 1");
});
