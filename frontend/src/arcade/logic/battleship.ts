// Evil battleship rules. Rien keeps a fleet on an N x N grid. When it cheats it may RE-PLACE its unsunk ships, but only to a
// placement that agrees with every clue already shown: each earlier hit is still covered, each earlier miss is still empty,
// sunk ships stay where they were sunk, and no ship that was not reported sunk is fully hit. It prefers a placement where the
// new shot misses. Pure code, no DOM; the search is a budgeted backtracking, so it stays fast on a phone and, when the budget
// runs out, it simply keeps the current (already consistent) fleet.

export const N = 8;
export const FLEET = [4, 3, 3, 2] as const;
export const SHOT_LIMIT = 56;  // generous: an honest hunt needs about 40, and even an always-cheating Rien is beaten by a checkerboard hunt in under 56
export type Rnd = () => number;

export interface Ship { size: number; cells: number[]; sunk: boolean }
export interface Board {
  ships: Ship[];
  /** cell index (y * N + x) -> true when that shot hit. */
  shots: Map<number, boolean>;
}
export interface ShotResult { cell: number; hit: boolean; sunk: Ship | null; moved: boolean; repeat: boolean }

/** Every legal position of a ship of `size` (horizontal or vertical) as lists of cell indexes. */
export function placements(size: number): number[][] {
  const out: number[][] = [];
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
    if (x + size <= N) out.push(Array.from({ length: size }, (_, i) => y * N + x + i));
    if (y + size <= N) out.push(Array.from({ length: size }, (_, i) => (y + i) * N + x));
  }
  return out;
}
const ALL = new Map<number, number[][]>([...new Set<number>(FLEET)].map((s) => [s, placements(s)]));

function shuffle<T>(a: T[], rnd: Rnd): T[] {
  for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}

/** A random fleet with no overlaps. */
export function newBoard(rnd: Rnd = Math.random): Board {
  const taken = new Set<number>(), ships: Ship[] = [];
  for (const size of FLEET) {
    const ok = ALL.get(size)!.filter((p) => p.every((c) => !taken.has(c)));
    const cells = ok[Math.floor(rnd() * ok.length)];
    cells.forEach((c) => taken.add(c));
    ships.push({ size, cells, sunk: false });
  }
  return { ships, shots: new Map() };
}

const shipAt = (b: Board, cell: number): Ship | undefined => b.ships.find((s) => s.cells.includes(cell));

/**
 * Search for a placement of the unsunk ships that agrees with every clue and leaves `avoid` empty. Returns the new cell lists
 * (aligned with the unsunk ships, in order) or null. Budgeted: `budget` nodes at most.
 */
export function findPlacement(b: Board, avoid: number, rnd: Rnd, budget = 6000): number[][] | null {
  const blocked = new Set<number>([avoid]);
  for (const [c, hit] of b.shots) if (!hit) blocked.add(c);
  const sunkCells = new Set<number>();
  for (const s of b.ships) if (s.sunk) s.cells.forEach((c) => { sunkCells.add(c); blocked.add(c); });
  const open = b.ships.filter((s) => !s.sunk).sort((a, c) => c.size - a.size);  // big ships first prune the most
  const need = new Set<number>();  // hits that only an unsunk ship can explain
  for (const [c, hit] of b.shots) if (hit && !sunkCells.has(c)) need.add(c);
  // Candidate placements per ship: inside the free cells and with at least one unshot cell (else the ship would be sunk).
  const cand = open.map((s) => shuffle(ALL.get(s.size)!.filter((p) => p.every((c) => !blocked.has(c)) && p.some((c) => !b.shots.has(c))), rnd));
  const left: number[] = [];  // cells the ships from i on can still cover
  let acc = 0;
  for (let i = open.length - 1; i >= 0; i--) { acc += open[i].size; left[i] = acc; }
  const used = new Set<number>(), chosen: number[][] = [];
  let nodes = 0;
  const go = (i: number, missing: number): boolean => {
    if (missing === 0 && i === open.length) return true;
    if (i === open.length || missing > left[i]) return false;
    for (const p of cand[i]) {
      if (++nodes > budget) return false;
      if (p.some((c) => used.has(c))) continue;
      const cover = p.reduce((n, c) => n + (need.has(c) ? 1 : 0), 0);
      p.forEach((c) => used.add(c)); chosen.push(p);
      if (go(i + 1, missing - cover)) return true;
      p.forEach((c) => used.delete(c)); chosen.pop();
    }
    return false;
  };
  if (!go(0, need.size)) return null;
  // `open` was sorted by size; hand the lists back in the board's own order of unsunk ships.
  const byShip = new Map(open.map((s, i) => [s, chosen[i]]));
  return b.ships.filter((s) => !s.sunk).map((s) => byShip.get(s)!);
}

/**
 * Fire at `cell`. `cheat` is asked only when cheating would change something (the shot would hit and another consistent fleet
 * exists); if it says yes, the unsunk ships move first, so the shot lands on a fleet that still matches every earlier clue.
 */
export function shoot(b: Board, cell: number, cheat: () => boolean, rnd: Rnd = Math.random): ShotResult {
  if (b.shots.has(cell)) return { cell, hit: b.shots.get(cell)!, sunk: null, moved: false, repeat: true };
  let moved = false;
  const hitNow = shipAt(b, cell);
  if (hitNow && !hitNow.sunk) {
    const alt = findPlacement(b, cell, rnd);
    if (alt && cheat()) {
      b.ships.filter((s) => !s.sunk).forEach((s, i) => { s.cells = alt[i]; });
      moved = true;
    }
  }
  const ship = shipAt(b, cell);
  const hit = !!ship;
  b.shots.set(cell, hit);
  let sunk: Ship | null = null;
  if (ship && !ship.sunk && ship.cells.every((c) => b.shots.has(c))) { ship.sunk = true; sunk = ship; }
  return { cell, hit, sunk, moved, repeat: false };
}

export const won = (b: Board): boolean => b.ships.every((s) => s.sunk);
