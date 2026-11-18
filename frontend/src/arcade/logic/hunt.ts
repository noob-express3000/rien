// The hunted maze, with no DOM (spec .kiro/specs/hunted-maze). The one game in the arcade that does not cheat: the hunters are
// very good, and they know only what they perceive. Sight runs along straight corridors and never through walls; hearing is
// measured along the corridors; and what one hunter perceives, all of them learn. The world is stepped in fixed ticks, so the
// game, the property tests and the win-rate simulation (huntsim.ts) all run exactly this code.
import {
  applyShift, borderExit, braid, carveMaze, carveRooms, distances, planShift, type Cell, type Grid, type Rnd, type ShiftPlan,
} from "./mazecore.ts";

export const VEC: ReadonlyArray<readonly [number, number]> = [[0, -1], [1, 0], [0, 1], [-1, 0]];  // north, east, south, west

export interface LevelCfg {
  size: number; hunters: number; rooms: number; braid: number;
  /** ms per hunter step, ms of visible aim before a hunter fires, chance a faced hunter steps out of your line */
  moveMs: number; aimMs: number; dodge: number;
  /** ms between shifts, and how many corridors close (and walls open) in one */
  shiftMs: number; shiftN: number;
  /** how many hunters (after the cutter and the lead chaser) wait in ambush beside your likely route instead of chasing */
  ambush: number;
  /** shots to bring one hunter down */
  hunterHp: number;
}
export const LEVELS: readonly LevelCfg[] = [
  { size: 25, hunters: 3, rooms: 3, braid: 0.35, moveMs: 320, aimMs: 450, dodge: 0.45, shiftMs: 16000, shiftN: 3, ambush: 1, hunterHp: 2 },
  { size: 33, hunters: 4, rooms: 4, braid: 0.35, moveMs: 290, aimMs: 410, dodge: 0.6, shiftMs: 14000, shiftN: 4, ambush: 2, hunterHp: 2 },
  { size: 41, hunters: 5, rooms: 5, braid: 0.3, moveMs: 260, aimMs: 390, dodge: 0.75, shiftMs: 12000, shiftN: 5, ambush: 3, hunterHp: 3 },
];
export const RULES = {
  playerHp: 3, sight: 16, stepNoise: 6, shotNoise: 20, fireMs: 400, recoverMs: 900,
  respawnMs: 20000, respawnAway: 12, warnMs: 2000, forgetMs: 12000, searchRadius: 6,
} as const;

export interface Player { x: number; y: number; face: number; hp: number; fireAt: number }
export interface Hunter {
  id: number; x: number; y: number; hp: number; alive: boolean;
  /** when its aimed shot goes off, or null; the eye brightens while this runs */
  aimAt: number | null; aimFrom: number;
  readyAt: number; respawnAt: number; goal: Cell | null;
  /** the last-known spot it already reached and is now searching around (so it does not keep walking back to it) */
  searched: string | null;
}
/** What every hunter knows about you: where you were last seen or heard, and when. Shared, like a radio. */
export interface Known { x: number; y: number; at: number; seen: boolean }
export type Ev =
  | { k: "shot" } | { k: "hit"; id: number } | { k: "down"; id: number } | { k: "aim"; id: number } | { k: "fire"; id: number; hit: boolean }
  | { k: "spotted" } | { k: "warn"; cells: [number, number][] } | { k: "shift"; changed: [number, number][] } | { k: "respawn"; id: number }
  | { k: "won" } | { k: "lost" };

export interface World {
  level: number; cfg: LevelCfg; g: Grid; exit: Cell; me: Player; hunters: Hunter[]; known: Known | null;
  t: number; rnd: Rnd; nextShift: number; plan: ShiftPlan | null; over: null | "won" | "lost"; events: Ev[];
  /** bumped whenever walls change, so cached distance fields know they are stale */
  version: number; cache: Map<string, Int32Array>;
}

const key = (c: Cell) => `${c.x},${c.y}`;
const same = (a: Cell, b: Cell) => a.x === b.x && a.y === b.y;

/** A new level: a big maze with loops and rooms, the door far from the start, hunters spread out away from you. */
export function newWorld(level: number, rnd: Rnd): World {
  const cfg = LEVELS[Math.min(level, LEVELS.length - 1)];
  const start: Cell = { x: 1, y: 1 };
  const g = carveMaze(cfg.size, cfg.size, rnd);
  braid(g, cfg.braid, rnd);
  carveRooms(g, cfg.rooms, rnd, [start]);
  const exit = borderExit(g, start);
  const W = g[0].length;
  const d = distances(g, start);
  const me: Player = { x: 1, y: 1, face: VEC.findIndex(([dx, dy]) => g[1 + dy][1 + dx] === 0), hp: RULES.playerHp, fireAt: 0 };
  const w: World = { level, cfg, g, exit, me, hunters: [], known: null, t: 0, rnd, nextShift: cfg.shiftMs, plan: null, over: null,
    events: [], version: 0, cache: new Map() };
  // hunters start far from you (at least half the farthest walk), not in your line of sight, and not on top of each other
  const far = Math.max(...d);
  const spots: Cell[] = [];
  for (let y = 1; y < g.length - 1; y++) for (let x = 1; x < W - 1; x++) {
    if (g[y][x] === 0 && d[y * W + x] >= far / 2 && !inLine(g, me, { x, y }, RULES.sight)) spots.push({ x, y });
  }
  for (let i = 0; i < cfg.hunters; i++) {
    const free = spots.filter((s) => w.hunters.every((h) => Math.abs(h.x - s.x) + Math.abs(h.y - s.y) > 4));
    const s = (free.length ? free : spots)[Math.floor(rnd() * (free.length || spots.length))] ?? { x: exit.x, y: exit.y };
    w.hunters.push({ id: i, x: s.x, y: s.y, hp: cfg.hunterHp, alive: true, aimAt: null, aimFrom: 0, readyAt: 300 * i, respawnAt: 0, goal: null, searched: null });
  }
  return w;
}

/** True when `b` is in a straight, clear line from `a` (same row or column, only open cells between), within `range`. */
export function inLine(g: Grid, a: Cell, b: Cell, range: number): boolean {
  if (a.x !== b.x && a.y !== b.y) return false;
  const n = Math.abs(a.x - b.x) + Math.abs(a.y - b.y);
  if (n > range) return false;
  const sx = Math.sign(b.x - a.x), sy = Math.sign(b.y - a.y);
  for (let k = 1; k < n; k++) if (g[a.y + sy * k]?.[a.x + sx * k] !== 0) return false;
  return true;
}

/** Walking distances to `to` (cached until the walls change). `avoid` cells are treated as blocked, for flanking. */
function field(w: World, to: Cell, avoid?: ReadonlySet<number>): Int32Array {
  const k = `${w.version}|${key(to)}|${avoid ? [...avoid].join(".") : ""}`;
  let f = w.cache.get(k);
  if (!f) {
    if (w.cache.size > 64) w.cache.clear();
    f = distances(w.g, to, avoid);
    w.cache.set(k, f);
  }
  return f;
}
const walk = (w: World, from: Cell, to: Cell) => field(w, to)[from.y * w.g[0].length + from.x];

/** The cells of the walking route from `from` to `to` (excluding `from`), following a distance field. */
function route(w: World, from: Cell, to: Cell, avoid?: ReadonlySet<number>): Cell[] {
  const W = w.g[0].length, f = field(w, to, avoid), out: Cell[] = [];
  let c = from;
  if (f[c.y * W + c.x] < 0) return out;
  while (!same(c, to) && out.length < 4000) {
    const here = f[c.y * W + c.x];
    const next = VEC.map(([dx, dy]) => ({ x: c.x + dx, y: c.y + dy })).find((n) => f[n.y * W + n.x] === here - 1 && w.g[n.y]?.[n.x] === 0);
    if (!next) break;
    out.push(next); c = next;
  }
  return out;
}

const occupied = (w: World, c: Cell, except?: Hunter) =>
  same(c, w.me) || w.hunters.some((h) => h.alive && h !== except && same(h, c));

/** A noise at `src`: every hunter within `radius` steps (walking) hears it, and then all of them know where it came from. */
function noise(w: World, src: Cell, radius: number): void {
  const W = w.g[0].length, f = distances(w.g, src);
  if (w.hunters.some((h) => h.alive && f[h.y * W + h.x] >= 0 && f[h.y * W + h.x] <= radius)) {
    w.known = { x: src.x, y: src.y, at: w.t, seen: false };
  }
}

// ---------------------------------------------------------------- the player's actions

export function turn(w: World, d: number): void { if (!w.over) w.me.face = (((w.me.face + d) % 4) + 4) % 4; }

/** One step forward (or back, facing the same way). Footsteps carry a few cells. Returns true if you moved. */
export function step(w: World, back = false): boolean {
  if (w.over) return false;
  const [dx, dy] = VEC[w.me.face], s = back ? -1 : 1;
  const to = { x: w.me.x + dx * s, y: w.me.y + dy * s };
  if (w.g[to.y]?.[to.x] !== 0 || occupied(w, to)) return false;
  w.me.x = to.x; w.me.y = to.y;
  noise(w, w.me, RULES.stepNoise);
  if (same(w.me, w.exit)) { w.over = "won"; w.events.push({ k: "won" }); }
  return true;
}

/** Fire along the way you face. The first hunter in the line before a wall is hit. Loud: every hunter in range hears it. */
export function fire(w: World): boolean {
  if (w.over || w.t < w.me.fireAt) return false;
  w.me.fireAt = w.t + RULES.fireMs;
  w.events.push({ k: "shot" });
  const [dx, dy] = VEC[w.me.face];
  for (let k = 1; k <= RULES.sight; k++) {
    const c = { x: w.me.x + dx * k, y: w.me.y + dy * k };
    if (w.g[c.y]?.[c.x] !== 0) break;
    const h = w.hunters.find((m) => m.alive && same(m, c));
    if (h) {
      h.hp -= 1; h.aimAt = null;
      if (h.hp <= 0) { h.alive = false; h.respawnAt = w.t + RULES.respawnMs; w.events.push({ k: "down", id: h.id }); }
      else w.events.push({ k: "hit", id: h.id });
      break;
    }
  }
  noise(w, w.me, RULES.shotNoise);
  return true;
}

// ---------------------------------------------------------------- the hunters

/** What a hunter perceives of you this moment: your cell and the way you face if it can see you, otherwise nothing. */
export interface Seen { x: number; y: number; face: number }
export function perceive(w: World, h: Hunter): Seen | null {
  return h.alive && inLine(w.g, h, w.me, RULES.sight) ? { x: w.me.x, y: w.me.y, face: w.me.face } : null;
}

/** Does someone at `p`, facing `face`, have `c` straight ahead? */
const facesTo = (g: Grid, p: Seen, c: Cell) => {
  const [dx, dy] = VEC[p.face];
  return inLine(g, p, c, RULES.sight) && Math.sign(c.x - p.x) === dx && Math.sign(c.y - p.y) === dy;
};

/** Where you came in: public, like the door. */
export const START: Cell = { x: 1, y: 1 };

/**
 * Pick where a hunter heads when it cannot see you. Uses only the shared `known`, the map, the start and the door (both public),
 * never your actual position. Before anyone has perceived you, they assume you are somewhere on the way from the start to the door.
 */
function goalFor(w: World, h: Hunter): Cell {
  const K = w.known, W = w.g[0].length;
  const randomNear = (c: Cell, r: number): Cell => {
    const f = field(w, c), pool: Cell[] = [];
    for (let i = 0; i < f.length; i++) if (f[i] > 1 && f[i] <= r) pool.push({ x: i % W, y: Math.floor(i / W) });
    return pool.length ? pool[Math.floor(w.rnd() * pool.length)] : c;
  };
  const keep = () => !!h.goal && !same(h, h.goal) && walk(w, h, h.goal) > 0;
  const r = route(w, K ?? START, w.exit);  // your likely way out, from where you were last perceived (or came in)
  if (h.id === 0) return r.length ? r[Math.floor(r.length / 2)] : w.exit;  // the cutter: stands on that way, between you and the door
  if (h.id >= 2 && h.id < 2 + w.cfg.ambush && r.length > 6) {
    // an ambusher: waits in a side opening beside that way, so you pass it at arm's length and side-on
    const at = r[Math.min(r.length - 2, Math.floor((r.length * (h.id - 1)) / (w.cfg.ambush + 2)))];
    const onRoute = new Set(r.map(key));
    const nook = VEC.map(([dx, dy]) => ({ x: at.x + dx, y: at.y + dy })).find((c) => w.g[c.y]?.[c.x] === 0 && !onRoute.has(key(c)));
    if (nook) return nook;
  }
  if (!K) return keep() && r.some((c) => same(c, h.goal as Cell)) ? h.goal as Cell : r.length ? r[Math.floor(w.rnd() * r.length)] : randomNear(h, 14);  // sweep the likely way
  if (same(h, K)) h.searched = key(K);  // got there and you are gone: search around it
  if (h.searched === key(K)) return keep() && !same(h.goal as Cell, K) ? h.goal as Cell : randomNear(K, RULES.searchRadius);
  return K;
}

/** One decision for one hunter. It is given only what it perceives (`seen`) and the shared knowledge; never the player. */
export function act(w: World, h: Hunter, seen: Seen | null): void {
  const { cfg, g } = w;
  if (seen) {
    if (w.known?.seen !== true || !same(w.known, seen)) w.events.push({ k: "spotted" });
    w.known = { x: seen.x, y: seen.y, at: w.t, seen: true };
    // you are facing it and could shoot: it may step out of your line instead of trading shots
    if (facesTo(g, seen, h) && w.rnd() < cfg.dodge) {
      const side = VEC.map(([dx, dy]) => ({ x: h.x + dx, y: h.y + dy }))
        .filter((c) => g[c.y]?.[c.x] === 0 && !occupied(w, c, h) && !inLine(g, seen, c, RULES.sight));
      if (side.length) { const c = side[Math.floor(w.rnd() * side.length)]; h.x = c.x; h.y = c.y; h.readyAt = w.t + cfg.moveMs * 0.6; return; }
    }
    h.aimAt = w.t + cfg.aimMs; h.aimFrom = w.t;
    w.events.push({ k: "aim", id: h.id });
    return;
  }
  const goal = goalFor(w, h);
  h.goal = goal;
  // flanking: the second chaser and later avoid the first chaser's route, so they arrive from another side when the maze allows
  let avoid: Set<number> | undefined;
  if (w.known && h.id >= 2) {
    const lead = w.hunters.find((m) => m.alive && m.id === 1);
    if (lead) {
      const W = g[0].length;
      avoid = new Set(route(w, lead, goal).slice(0, -1).map((c) => c.y * W + c.x));
    }
  }
  let path = route(w, h, goal, avoid);
  if (!path.length && avoid) path = route(w, h, goal);
  const next = path[0];
  if (next && !occupied(w, next, h)) { h.x = next.x; h.y = next.y; }
  else if (!next) h.goal = null;
  h.readyAt = w.t + cfg.moveMs;
}

// ---------------------------------------------------------------- time

/** Advance the world by `dt` ms: shots land, hunters act when ready, the dead come back, the walls shift. */
export function tick(w: World, dt: number): void {
  if (w.over) return;
  w.t += dt;
  const { g } = w;
  if (w.known && w.t - w.known.at > RULES.forgetMs) w.known = null;
  for (const h of w.hunters) {
    if (!h.alive) {
      if (w.t >= h.respawnAt) respawn(w, h);
      continue;
    }
    if (h.aimAt !== null) {  // the shot goes off when the aim runs out; it hits only if you are still in its line
      if (w.t < h.aimAt) continue;
      const hit = inLine(g, h, w.me, RULES.sight);
      h.aimAt = null; h.readyAt = w.t + RULES.recoverMs;
      w.events.push({ k: "fire", id: h.id, hit });
      if (hit) { w.me.hp -= 1; if (w.me.hp <= 0) { w.over = "lost"; w.events.push({ k: "lost" }); return; } }
      continue;
    }
    if (w.t < h.readyAt) continue;
    act(w, h, perceive(w, h));
  }
  // the walls: a random plan, shown `warnMs` ahead, then carried out (never sealing you in)
  if (!w.plan && w.t >= w.nextShift - RULES.warnMs) {
    w.plan = planShift(g, w.cfg.shiftN, w.rnd, [w.exit, { x: 1, y: 1 }]);
    w.events.push({ k: "warn", cells: [...w.plan.close, ...w.plan.open] });
  }
  if (w.plan && w.t >= w.nextShift) {
    const done = applyShift(g, w.plan, w.me, w.exit, w.hunters.filter((h) => h.alive));
    w.plan = null; w.nextShift += w.cfg.shiftMs;
    if (done.close.length || done.open.length) { w.version += 1; w.events.push({ k: "shift", changed: [...done.close, ...done.open] }); }
  }
}

/** A downed hunter comes back far from you and out of your sight. */
function respawn(w: World, h: Hunter): void {
  const W = w.g[0].length, d = distances(w.g, w.me), pool: Cell[] = [];
  for (let i = 0; i < d.length; i++) {
    const c = { x: i % W, y: Math.floor(i / W) };
    if (d[i] >= RULES.respawnAway && !inLine(w.g, w.me, c, RULES.sight) && !occupied(w, c)) pool.push(c);
  }
  if (!pool.length) { h.respawnAt = w.t + 2000; return; }
  const c = pool[Math.floor(w.rnd() * pool.length)];
  Object.assign(h, { x: c.x, y: c.y, hp: w.cfg.hunterHp, alive: true, aimAt: null, readyAt: w.t + w.cfg.moveMs, goal: null, searched: null });
  w.events.push({ k: "respawn", id: h.id });
}

/** Straight-line bearing and walking-free distance to the door, relative to the way you face (0 = ahead, 1 = right, ...). */
export function exitBearing(w: World): { angle: number; dist: number } {
  const dx = w.exit.x - w.me.x, dy = w.exit.y - w.me.y;
  const abs = Math.atan2(dx, -dy);  // 0 = north, clockwise
  const rel = abs - (w.me.face * Math.PI) / 2;
  return { angle: Math.atan2(Math.sin(rel), Math.cos(rel)), dist: Math.round(Math.hypot(dx, dy)) };
}

/** Take the events since the last call (the view plays them as sounds and effects). */
export function drain(w: World): Ev[] { const e = w.events; w.events = []; return e; }
