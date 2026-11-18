// A scripted player for the hunted maze, and the win-rate simulation (spec R6). The bot plays by the person's rules: it sees
// only along straight corridors, it must turn before it steps, it reacts after a delay and acts at a person's pace. It does know
// the whole map (a person learns it as they go, or pings), so its rates are an upper bound for a careful player.
// Run the report: node src/arcade/logic/huntsim.ts [seeds]
import { RULES, VEC, drain, fire, inLine, newWorld, step, tick, turn, type Hunter, type World } from "./hunt.ts";
import { distances, seeded, type Cell } from "./mazecore.ts";

export interface BotPace { stepMs: number; turnMs: number; reactMs: number }
export const HUMAN: BotPace = { stepMs: 240, turnMs: 180, reactMs: 280 };
const TICK = 50, LIMIT = 8 * 60 * 1000;

export interface Outcome { won: boolean; ms: number; hp: number; kills: number }

/** Turn toward a direction by the shorter way. */
const towards = (face: number, want: number) => (((want - face) % 4) + 4) % 4 === 3 ? -1 : 1;

export function playLevel(level: number, seed: number, pace: BotPace = HUMAN): Outcome {
  const w: World = newWorld(level, seeded(seed));
  const W = w.g[0].length;
  let busyUntil = 0, kills = 0;
  const noticed = new Map<number, number>();  // hunter id -> when it came into view
  const visible = (): Hunter[] => w.hunters.filter((h) => h.alive && inLine(w.g, w.me, h, RULES.sight));
  while (!w.over && w.t < LIMIT) {
    tick(w, TICK);
    for (const e of drain(w)) if (e.k === "down") kills += 1;
    if (w.over || w.t < busyUntil) continue;
    const vis = visible();
    for (const h of vis) if (!noticed.has(h.id)) noticed.set(h.id, w.t);
    for (const id of [...noticed.keys()]) if (!vis.some((h) => h.id === id)) noticed.delete(id);
    const ready = vis.filter((h) => w.t - (noticed.get(h.id) ?? w.t) >= pace.reactMs);
    if (ready.length) {
      const target = ready.sort((a, b) => Math.abs(a.x - w.me.x) + Math.abs(a.y - w.me.y) - (Math.abs(b.x - w.me.x) + Math.abs(b.y - w.me.y)))[0];
      const want = VEC.findIndex(([dx, dy]) => Math.sign(target.x - w.me.x) === dx && Math.sign(target.y - w.me.y) === dy);
      if (want === w.me.face) {
        if (w.t >= w.me.fireAt) { fire(w); continue; }
        // can't shoot yet and it is about to: get out of the line (turn, then step) if there is a side way
        if (target.aimAt !== null && target.aimAt - w.t < 400) {
          const side = [1, 3].map((d) => (w.me.face + d) % 4).find((f) => {
            const c = { x: w.me.x + VEC[f][0], y: w.me.y + VEC[f][1] };
            return w.g[c.y]?.[c.x] === 0 && !vis.some((h) => inLine(w.g, c, h, RULES.sight));
          });
          if (side !== undefined) { turn(w, towards(w.me.face, side)); busyUntil = w.t + pace.turnMs; continue; }
        }
        continue;  // hold and wait for the gun
      }
      turn(w, towards(w.me.face, want)); busyUntil = w.t + pace.turnMs;
      continue;
    }
    // nobody in view: walk the shortest way to the door
    const f = distances(w.g, w.exit);
    const here = f[w.me.y * W + w.me.x];
    const want = VEC.findIndex(([dx, dy]) => f[(w.me.y + dy) * W + (w.me.x + dx)] === here - 1 && here > 0);
    if (want < 0) { busyUntil = w.t + pace.stepMs; continue; }
    if (want !== w.me.face) { turn(w, towards(w.me.face, want)); busyUntil = w.t + pace.turnMs; continue; }
    step(w); busyUntil = w.t + pace.stepMs;
  }
  return { won: w.over === "won", ms: w.t, hp: w.me.hp, kills };
}

export interface Rate { level: number; games: number; wins: number; rate: number; medianWinS: number | null; avgKills: number }
export function winRates(seeds: number, levels = [0, 1, 2], pace: BotPace = HUMAN): Rate[] {
  return levels.map((level) => {
    const out = Array.from({ length: seeds }, (_, i) => playLevel(level, 1000 * (level + 1) + i, pace));
    const wins = out.filter((o) => o.won), times = wins.map((o) => o.ms / 1000).sort((a, b) => a - b);
    return { level, games: seeds, wins: wins.length, rate: wins.length / seeds,
      medianWinS: times.length ? Math.round(times[Math.floor(times.length / 2)]) : null,
      avgKills: Math.round((out.reduce((s, o) => s + o.kills, 0) / seeds) * 10) / 10 };
  });
}

/** Where a cell is, for messages. */
export const at = (c: Cell) => `(${c.x}, ${c.y})`;

if (process.argv[1]?.endsWith("huntsim.ts")) {
  const n = Number(process.argv[2] ?? 100);
  for (const r of winRates(n)) {
    console.log(`level ${r.level + 1}: won ${r.wins}/${r.games} (${Math.round(r.rate * 100)}%), median win ${r.medianWinS ?? "-"} s, ${r.avgKills} kills per game`);
  }
}
