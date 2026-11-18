// The maze rules, with no DOM: carving, loops, rooms, the door, and fair wall shifts. The hunted maze (hunt.ts) runs on this.
// Property-tested in mazecore.test.ts and hunt.test.ts. Guarantees: every maze is connected and solvable; a shift is random,
// announced before it happens, never seals you off from the door, never closes an occupied cell, and never touches the border.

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

// ---------------------------------------------------------------- the hunted maze (spec .kiro/specs/hunted-maze): loops, rooms,
// one door in the outer wall, and shifts that are random and announced, never aimed at you.

const interior = (g: Grid, x: number, y: number) => x > 0 && y > 0 && x < g[0].length - 1 && y < g.length - 1;
const openAround = (g: Grid, x: number, y: number) => DIRS.filter(([dx, dy]) => g[y + dy]?.[x + dx] === 0).length;

/** Loops: knock through the end wall of about `fraction` of the dead ends, so there is more than one way round. */
export function braid(g: Grid, fraction: number, rnd: Rnd = Math.random): void {
  const ends: Cell[] = [];
  for (let y = 1; y < g.length - 1; y++) for (let x = 1; x < g[0].length - 1; x++) if (g[y][x] === 0 && openAround(g, x, y) === 1) ends.push({ x, y });
  for (const { x, y } of shuffled(ends, rnd)) {
    if (rnd() >= fraction || openAround(g, x, y) !== 1) continue;  // an earlier knock may already have opened it
    const ways = shuffled([...DIRS], rnd).filter(([dx, dy]) =>
      g[y + dy][x + dx] === 1 && interior(g, x + dx, y + dy) && g[y + 2 * dy]?.[x + 2 * dx] === 0 && interior(g, x + 2 * dx, y + 2 * dy));
    if (ways.length) g[y + ways[0][1]][x + ways[0][0]] = 0;
  }
}

/** Open rooms: `n` rectangles of 3 or 5 cells a side on odd coordinates, away from the cells in `avoid`. */
export function carveRooms(g: Grid, n: number, rnd: Rnd = Math.random, avoid: Cell[] = []): void {
  const W = g[0].length, H = g.length;
  for (let k = 0, tries = 0; k < n && tries < n * 20; tries++) {
    const w = rnd() < 0.5 ? 3 : 5, h = rnd() < 0.5 ? 3 : 5;
    const x0 = 1 + 2 * Math.floor(rnd() * Math.max(1, (W - 2 - w) / 2)), y0 = 1 + 2 * Math.floor(rnd() * Math.max(1, (H - 2 - h) / 2));
    if (x0 + w > W - 1 || y0 + h > H - 1) continue;
    if (avoid.some((a) => a.x >= x0 - 2 && a.x < x0 + w + 2 && a.y >= y0 - 2 && a.y < y0 + h + 2)) continue;
    for (let y = y0; y < y0 + h; y++) for (let x = x0; x < x0 + w; x++) g[y][x] = 0;
    k += 1;
  }
}

/** Breadth-first distances from one cell through open cells (-1 = unreachable). Flat and typed: the hunters call it a lot. */
export function distances(g: Grid, from: Cell, blocked?: ReadonlySet<number>): Int32Array {
  const W = g[0].length, H = g.length, d = new Int32Array(W * H).fill(-1);
  if (g[from.y]?.[from.x] !== 0) return d;
  const q = new Int32Array(W * H);
  let head = 0, tail = 0;
  d[from.y * W + from.x] = 0; q[tail++] = from.y * W + from.x;
  while (head < tail) {
    const i = q[head++], x = i % W, y = (i - x) / W;
    for (const [dx, dy] of DIRS) {
      const nx = x + dx, ny = y + dy, j = ny * W + nx;
      if (nx < 0 || ny < 0 || nx >= W || ny >= H || g[ny][nx] !== 0 || d[j] !== -1 || blocked?.has(j)) continue;
      d[j] = d[i] + 1; q[tail++] = j;
    }
  }
  return d;
}

/**
 * The one exit: a door in the outer wall, on the far side of the maze from `from` (so it never sits beside the start), at the
 * open edge cell there that is the longest walk away. Opens it; returns it.
 */
export function borderExit(g: Grid, from: Cell): Cell {
  const W = g[0].length, H = g.length, d = distances(g, from);
  let best: Cell = { x: W - 1, y: H - 2 }, far = -1;
  for (let y = 1; y < H - 1; y++) for (let x = 1; x < W - 1; x++) {
    const v = d[y * W + x];
    if (v <= far || (x !== 1 && y !== 1 && x !== W - 2 && y !== H - 2)) continue;
    if (Math.abs(x - from.x) + Math.abs(y - from.y) < (W + H) / 2 - 2) continue;  // the far side only
    far = v;
    best = x === W - 2 ? { x: W - 1, y } : y === H - 2 ? { x, y: H - 1 } : x === 1 ? { x: 0, y } : { x, y: 0 };
  }
  g[best.y][best.x] = 0;
  return best;
}

export interface ShiftPlan { close: [number, number][]; open: [number, number][] }

/**
 * A fair shift, chosen at random and shown before it happens: `n` corridor cells (two open neighbours, not in a room) that may
 * close, and `n` thin interior walls (open on both sides) that will open. Nothing here looks at where anyone is.
 */
export function planShift(g: Grid, n: number, rnd: Rnd = Math.random, protect: Cell[] = []): ShiftPlan {
  const closes: [number, number][] = [], opens: [number, number][] = [];
  const near = (x: number, y: number) => protect.some((p) => Math.abs(p.x - x) + Math.abs(p.y - y) <= 1);
  for (let y = 1; y < g.length - 1; y++) for (let x = 1; x < g[0].length - 1; x++) {
    if (near(x, y)) continue;
    if (g[y][x] === 0 && openAround(g, x, y) === 2) closes.push([x, y]);
    else if (g[y][x] === 1 && ((g[y][x - 1] === 0 && g[y][x + 1] === 0 && g[y - 1][x] === 1 && g[y + 1][x] === 1)
      || (g[y - 1][x] === 0 && g[y + 1][x] === 0 && g[y][x - 1] === 1 && g[y][x + 1] === 1))) opens.push([x, y]);
  }
  return { close: shuffled(closes, rnd).slice(0, n), open: shuffled(opens, rnd).slice(0, n) };
}

/**
 * Carry out a plan. Walls open first; then each corridor closes unless someone stands in it, or closing it would cut `me` off
 * from `exit` (that cell simply stays open). Returns what actually changed.
 */
export function applyShift(g: Grid, plan: ShiftPlan, me: Cell, exit: Cell, occupied: Cell[] = []): ShiftPlan {
  const done: ShiftPlan = { close: [], open: [] };
  for (const [x, y] of plan.open) if (interior(g, x, y) && g[y][x] === 1) { g[y][x] = 0; done.open.push([x, y]); }
  const W = g[0].length;
  for (const [x, y] of plan.close) {
    if (!interior(g, x, y) || g[y][x] !== 0 || (x === exit.x && y === exit.y) || (x === me.x && y === me.y)) continue;
    if (occupied.some((o) => o.x === x && o.y === y)) continue;
    g[y][x] = 1;
    if (distances(g, me)[exit.y * W + exit.x] < 0) g[y][x] = 0;  // never seal you in
    else done.close.push([x, y]);
  }
  return done;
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
