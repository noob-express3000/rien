// The maze rules, with no DOM. Both the flat and the 3D maze run on this, and it is property-tested (mazecore.test.ts).
// Guarantees: the maze is solvable; a wall shift never seals the route to the exit or to any cell in `keep` (the shards you
// still need), never closes the exit, the player's cell or a kept cell, and never touches the outer border.

export type Grid = number[][];  // 1 = wall, 0 = open
export interface Cell { x: number; y: number }
export type Rnd = () => number;

const DIRS: ReadonlyArray<readonly [number, number]> = [[1, 0], [-1, 0], [0, 1], [0, -1]];

function shuffled<T>(xs: T[], rnd: Rnd): T[] {
  const a = xs.slice();
  for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}

/** A perfect maze on an odd-by-odd grid, carved from (1, 1). Iterative, so a big maze cannot overflow the stack. */
export function carveMaze(W: number, H: number, rnd: Rnd = Math.random): Grid {
  const g: Grid = Array.from({ length: H }, () => Array<number>(W).fill(1));
  const stack: Cell[] = [{ x: 1, y: 1 }];
  g[1][1] = 0;
  while (stack.length) {
    const { x, y } = stack[stack.length - 1];
    const next = shuffled([[2, 0], [-2, 0], [0, 2], [0, -2]] as const, rnd)
      .map(([dx, dy]) => ({ x: x + dx, y: y + dy, mx: x + dx / 2, my: y + dy / 2 }))
      .find((n) => n.x > 0 && n.y > 0 && n.x < W - 1 && n.y < H - 1 && g[n.y][n.x] === 1);
    if (!next) { stack.pop(); continue; }
    g[next.my][next.mx] = 0;
    g[next.y][next.x] = 0;
    stack.push({ x: next.x, y: next.y });
  }
  return g;
}

/** Shortest route from one cell to another through open cells (inclusive), or null. */
export function shortestPath(g: Grid, from: Cell, to: Cell): [number, number][] | null {
  if (g[from.y]?.[from.x] !== 0 || g[to.y]?.[to.x] !== 0) return null;
  const prev = new Map<string, string>();
  const key = (x: number, y: number) => `${x},${y}`;
  const q: [number, number][] = [[from.x, from.y]];
  prev.set(key(from.x, from.y), "");
  for (let head = 0; head < q.length; head++) {
    const [x, y] = q[head];
    if (x === to.x && y === to.y) {
      const out: [number, number][] = [];
      for (let k = key(x, y); k; k = prev.get(k) ?? "") { const [a, b] = k.split(",").map(Number); out.push([a, b]); }
      return out.reverse();
    }
    for (const [dx, dy] of DIRS) {
      const nx = x + dx, ny = y + dy;
      if (g[ny]?.[nx] === 0 && !prev.has(key(nx, ny))) { prev.set(key(nx, ny), key(x, y)); q.push([nx, ny]); }
    }
  }
  return null;
}

export interface Shift { closed: [number, number] | null; opened: [number, number] | null }

/**
 * The director's move: close a corridor on the route ahead of you (unless that would seal it), then quietly open one interior
 * wall elsewhere, because persistence pays. Mutates `g` and reports exactly which cells changed.
 */
/** How many steps ahead the director may close a corridor right now (3, 4, 5, ...). The game model picks among these. */
export function shiftCandidates(g: Grid, me: Cell, exit: Cell): number[] {
  const p = shortestPath(g, me, exit);
  if (!p || p.length < 6) return [];
  return Array.from({ length: Math.min(3, p.length - 4) }, (_, i) => 3 + i);
}

/** Dead ends (open cells with one open neighbour), far from `from` first. Shards go there: you have to go and get them. */
export function deadEnds(g: Grid, from: Cell, avoid: Cell[] = []): Cell[] {
  const out: { c: Cell; d: number }[] = [];
  for (let y = 1; y < g.length - 1; y++) for (let x = 1; x < g[0].length - 1; x++) {
    if (g[y][x] !== 0 || avoid.some((a) => a.x === x && a.y === y)) continue;
    const open = DIRS.filter(([dx, dy]) => g[y + dy][x + dx] === 0).length;
    if (open !== 1) continue;
    const p = shortestPath(g, from, { x, y });
    if (p) out.push({ c: { x, y }, d: p.length });
  }
  return out.sort((a, b) => b.d - a.d).map((o) => o.c);
}

/** Pick `n` shard cells among the far dead ends, spread out (no two within 4 steps of each other in a straight line). */
export function placeShards(g: Grid, from: Cell, exit: Cell, n: number, rnd: Rnd = Math.random): Cell[] {
  const pool = deadEnds(g, from, [from, exit]);
  const far = pool.slice(0, Math.max(n, Math.ceil(pool.length * 0.6)));
  const picked: Cell[] = [];
  for (const c of [...far].sort(() => rnd() - 0.5)) {
    if (picked.length >= n) break;
    if (picked.every((p) => Math.abs(p.x - c.x) + Math.abs(p.y - c.y) > 4)) picked.push(c);
  }
  for (const c of pool) { if (picked.length >= n) break; if (!picked.includes(c)) picked.push(c); }
  return picked;
}

export function shiftWalls(g: Grid, me: Cell, exit: Cell, rnd: Rnd = Math.random, pick: number | null = null,
  keep: Cell[] = []): Shift {
  const H = g.length, W = g[0].length;
  const out: Shift = { closed: null, opened: null };
  const p = shortestPath(g, me, exit);
  if (!p || p.length < 6) return out;
  const n = Math.min(3, p.length - 4);
  // the game model may choose which of the candidates to close; anything out of range is ignored and chance decides
  const i = pick !== null && Number.isInteger(pick) && pick >= 0 && pick < n ? pick : Math.floor(rnd() * n);
  const ahead = p[3 + i];
  const [ax, ay] = ahead;
  const kept = (x: number, y: number) => keep.some((k) => k.x === x && k.y === y);
  if (g[ay][ax] === 0 && !(ax === exit.x && ay === exit.y) && !(ax === me.x && ay === me.y) && !kept(ax, ay)) {
    g[ay][ax] = 1;
    if (shortestPath(g, me, exit) && keep.every((k) => shortestPath(g, me, k))) out.closed = [ax, ay];
    else g[ay][ax] = 0;  // never seal the exit or a shard: always winnable
  }
  const walls: [number, number][] = [];
  for (let y = 1; y < H - 1; y++) for (let x = 1; x < W - 1; x++) if (g[y][x] === 1 && !(out.closed && out.closed[0] === x && out.closed[1] === y)) walls.push([x, y]);
  if (walls.length) {
    const [wx, wy] = walls[Math.floor(rnd() * walls.length)];
    g[wy][wx] = 0;
    out.opened = [wx, wy];
  }
  return out;
}

/** A small deterministic generator, for tests and for replaying a maze. */
export function seeded(seed: number): Rnd {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
