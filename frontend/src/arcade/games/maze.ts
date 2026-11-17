// The maze: full screen, three levels, shards on dead ends that unlock the exit, and walls the director moves (the game model
// picks which corridor ahead of you to close). First person in 3D (./maze3d.ts, loaded on demand), flat when WebGL or motion is off.
import { el } from "../../dom";
import { shellWith } from "../../frame";
import { icon, type IconName } from "../../icon";
import { sound } from "../../sound";
import { Run, calm, type GameDef } from "../kit";
import { carveMaze, placeShards, shiftCandidates, shiftWalls, shortestPath, type Cell, type Grid } from "../logic/mazecore.ts";
import type { MazeView3D } from "../maze3d.ts";  // a type only: the 3D code itself loads on demand

// 3D when the browser has WebGL and the person has not turned motion off; flat otherwise, or if the graphics give out.
let prefer2d = false;
async function load3d(): Promise<typeof import("../maze3d.ts") | null> {
  if (prefer2d || calm()) return null;
  try { const m = await import("../maze3d.ts"); return m.webglAvailable() ? m : null; } catch { return null; }
}
function graphicsLost(run: Run): void {
  prefer2d = true;
  Run.note = "THE GRAPHICS GAVE OUT. PLAYING FLAT.";
  run.hooks.again();
}

const VEC: ReadonlyArray<readonly [number, number]> = [[0, -1], [1, 0], [0, 1], [-1, 0]];  // north, east, south, west
const LEVELS = [{ W: 17, H: 13, shards: 2 }, { W: 23, H: 17, shards: 3 }, { W: 29, H: 21, shards: 4 }];
const PINGS = 3;  // per level: light the next stretch of the route to the nearest thing you need

async function start(run: Run): Promise<void> {
  run.loading();
  const g3d = await load3d();
  const opp = run.opponent();
  const every = Math.max(3, (run.p.shift_every ?? 6) - 2);
  const t0 = Date.now();
  let level = 0, moves = 0, shifts = 0, over = false, paused = false;

  // ---- the overlay (built once): top line, map, banner, controls; the view underneath changes per level
  const levelPill = el("span", { class: "pill" }), shardPill = el("span", { class: "pill you" });
  const movePill = el("span", { class: "pill" }), timePill = el("span", { class: "pill" });
  const banner = el("div", { class: "m-banner", "aria-live": "polite" });
  const holder = el("div", { class: "m-view" });
  const MC = 5;
  const mini = g3d ? el("canvas", { class: "minimap", "aria-label": "map", role: "img" }) as HTMLCanvasElement : null;
  const hold = (ic: IconName, name: string, act: () => void, cls = "") => {
    const b = el("button", { class: `tile mbtn ${cls}`.trim(), type: "button", "aria-label": name }, icon(ic));
    let timer: number | undefined;
    const stop = () => { window.clearInterval(timer); timer = undefined; };
    b.addEventListener("pointerdown", (ev) => {  // hold to keep walking
      ev.preventDefault(); act(); stop();
      timer = window.setInterval(() => { if (!b.isConnected || over) stop(); else act(); }, 220);
    });
    for (const e of ["pointerup", "pointerleave", "pointercancel"]) b.addEventListener(e, stop);
    b.addEventListener("click", (ev) => { if ((ev as MouseEvent).detail === 0) act(); });  // keyboard activation
    return b;
  };
  const pingCount = el("span", { class: "m-badge" });
  const pingBtn = el("button", { class: "tile mbtn", type: "button", "aria-label": "ping the route" }, icon("ping"), pingCount);
  const mapBtn = el("button", { class: "tile mbtn", type: "button", "aria-label": "bigger map" }, icon("map"));

  // ---- per-level state
  let g: Grid = [], exit: Cell = { x: 0, y: 0 }, me: Cell = { x: 1, y: 1 }, turns = 0, shards: Cell[] = [], need = 0;
  let view3: MazeView3D | null = null, flat: HTMLCanvasElement | null = null, pingsLeft = PINGS;
  let lit: [number, number][] = [], litTimer: number | undefined;
  const seen = new Set<string>(), visited = new Set<string>(), recent: string[] = [];
  const facing = () => ((turns % 4) + 4) % 4;
  const key = (x: number, y: number) => `${x},${y}`;
  const exitOpen = () => shards.length === 0;

  const say = (msg: string, ms = 1300) => {
    banner.textContent = msg; banner.classList.add("on");
    window.setTimeout(() => { if (banner.textContent === msg) banner.classList.remove("on"); }, ms);
  };
  const hud = () => {
    levelPill.textContent = `L${level + 1}/${LEVELS.length}`;
    levelPill.setAttribute("aria-label", `level ${level + 1} of ${LEVELS.length}`);
    shardPill.textContent = exitOpen() ? "EXIT OPEN" : `SHARDS ${need - shards.length}/${need}`;
    shardPill.className = `pill ${exitOpen() ? "open" : "you"}`;
    movePill.textContent = `${moves} MOVES`;
    pingCount.textContent = String(pingsLeft);
    pingBtn.disabled = pingsLeft === 0;
  };
  const look = () => {  // straight lines of sight from where you stand, for the map
    seen.add(key(me.x, me.y));
    for (const [dx, dy] of VEC) for (let k = 1; k < 40; k++) {
      const x = me.x + dx * k, y = me.y + dy * k;
      if (g[y]?.[x] === undefined) break;
      seen.add(key(x, y));
      if (g[y][x] === 1) break;
    }
  };
  const drawMini = () => {
    if (!mini) return;
    const m = mini.getContext("2d") as CanvasRenderingContext2D;
    m.clearRect(0, 0, mini.width, mini.height);
    for (const k of seen) {
      const [x, y] = k.split(",").map(Number);
      m.fillStyle = g[y][x] === 1 ? "#2f6a12" : visited.has(k) ? "#1d3a0e" : "#0b1a07";
      m.fillRect(x * MC, y * MC, MC, MC);
    }
    m.fillStyle = "#ffb000";
    for (const [x, y] of lit) m.fillRect(x * MC + 1, y * MC + 1, MC - 2, MC - 2);
    m.fillStyle = "#d4ff4a";
    for (const s of shards) if (seen.has(key(s.x, s.y))) m.fillRect(s.x * MC + 1, s.y * MC + 1, MC - 2, MC - 2);
    if (seen.has(key(exit.x, exit.y))) { m.fillStyle = exitOpen() ? "#ffb000" : "#ff3b3b"; m.fillRect(exit.x * MC, exit.y * MC, MC, MC); }
    m.fillStyle = "#ffffff";
    m.fillRect(me.x * MC, me.y * MC, MC, MC);
    const [fx, fy] = VEC[facing()];
    m.fillRect(me.x * MC + MC / 2 - 1 + fx * MC, me.y * MC + MC / 2 - 1 + fy * MC, 2, 2);
  };
  const C = 20;
  const drawFlat = () => {
    if (!flat) return;
    const ctx = flat.getContext("2d") as CanvasRenderingContext2D;
    ctx.fillStyle = "#030503"; ctx.fillRect(0, 0, flat.width, flat.height);
    g.forEach((row, y) => row.forEach((v, x) => {
      if (v) { ctx.fillStyle = "#1c3a0c"; ctx.fillRect(x * C, y * C, C - 1, C - 1); }
      else if (visited.has(key(x, y))) { ctx.fillStyle = "#132a09"; ctx.fillRect(x * C + 7, y * C + 7, C - 14, C - 14); }
    }));
    ctx.fillStyle = "#ffb000";
    for (const [x, y] of lit) ctx.fillRect(x * C + 6, y * C + 6, C - 12, C - 12);
    ctx.fillStyle = "#d4ff4a";
    for (const s of shards) { ctx.beginPath(); ctx.moveTo(s.x * C + C / 2, s.y * C + 3); ctx.lineTo(s.x * C + C - 3, s.y * C + C / 2);
      ctx.lineTo(s.x * C + C / 2, s.y * C + C - 3); ctx.lineTo(s.x * C + 3, s.y * C + C / 2); ctx.fill(); }
    ctx.fillStyle = exitOpen() ? "#ffb000" : "#ff3b3b"; ctx.fillRect(exit.x * C + 4, exit.y * C + 4, C - 8, C - 8);
    ctx.fillStyle = "#ffffff"; ctx.fillRect(me.x * C + 4, me.y * C + 4, C - 8, C - 8);
  };
  const draw = () => {
    if (view3) { view3.setView(me.x, me.y, turns); look(); drawMini(); } else drawFlat();
    hud();
  };
  const clearPing = () => { window.clearTimeout(litTimer); lit = []; view3?.highlight([]); };

  const startLevel = () => {
    const L = LEVELS[level];
    view3?.dispose(); clearPing();
    g = carveMaze(L.W, L.H);
    exit = { x: L.W - 2, y: L.H - 2 };
    me = { x: 1, y: 1 };
    shards = placeShards(g, me, exit, L.shards);
    need = shards.length; pingsLeft = PINGS;
    seen.clear(); visited.clear(); visited.add(key(me.x, me.y));
    turns = Math.max(0, VEC.findIndex(([dx, dy]) => g[me.y + dy]?.[me.x + dx] === 0));  // face an open way
    view3 = g3d ? g3d.createMazeView(g, exit, () => graphicsLost(run)) : null;
    if (view3) { view3.setShards(shards); view3.setExitOpen(false); holder.replaceChildren(view3.canvas); flat = null; }
    else {
      flat = el("canvas", { width: L.W * C, height: L.H * C, class: "mazecanvas", tabindex: 0, "aria-label": "maze" }) as HTMLCanvasElement;
      flat.dataset.mode = "2d";
      holder.replaceChildren(flat);
    }
    if (mini) { mini.width = L.W * MC; mini.height = L.H * MC; }
    paused = false;
    draw();
    say(`LEVEL ${level + 1}: ${need} SHARD${need === 1 ? "" : "S"}`, 1600);
  };

  const doShift = () => {  // the director closes a corridor ahead; never one you still need (mazecore guarantees it)
    const s = shiftWalls(g, me, exit, Math.random, opp.take()?.pick ?? null, shards);
    if (s.closed) {
      run.cheats(); shifts += 1; sound.tick();
      if (lit.some(([x, y]) => x === s.closed?.[0] && y === s.closed?.[1])) clearPing();
    }
    const changed = [s.closed, s.opened].filter((c): c is [number, number] => !!c);
    if (changed.length) view3?.sync(changed);
    if (shifts >= 12) { run.p.cheat = 0; run.say("DIRECTOR: LOSING INTEREST"); }
  };

  const step = (dx: number, dy: number) => {
    if (over || paused || g[me.y + dy]?.[me.x + dx] !== 0) return;
    me.x += dx; me.y += dy; moves += 1;
    visited.add(key(me.x, me.y)); view3?.crumb(me.x, me.y);
    recent.push(dx > 0 ? "E" : dx < 0 ? "W" : dy > 0 ? "S" : "N");
    if (recent.length > 12) recent.shift();
    // one step before a shift, the game model is asked which corridor to close, so its answer is ready in time
    if (run.p.cheat > 0 && moves % every === every - 1) opp.ask({ candidates: shiftCandidates(g, me, exit), recent });
    if (shifts > 0) run.retries += 1;  // grit: steps taken after the walls first turned on you
    if (run.p.cheat > 0 && moves % every === 0) doShift();
    const got = shards.findIndex((s) => s.x === me.x && s.y === me.y);
    if (got >= 0) {
      shards.splice(got, 1); view3?.setShards(shards); sound.reply(); clearPing();
      if (exitOpen()) { view3?.setExitOpen(true); say("EXIT OPEN"); } else say(`SHARD ${need - shards.length}/${need}`, 900);
    }
    if (me.x === exit.x && me.y === exit.y) {
      if (!exitOpen()) say("LOCKED. FIND THE SHARDS.");
      else { draw(); return levelDone(); }
    }
    draw();
  };
  const levelDone = () => {
    level += 1; paused = true; sound.stamp();
    if (level < LEVELS.length) { say(`LEVEL ${level} CLEAR`, 1100); window.setTimeout(() => { if (root.isConnected) startLevel(); }, 1100); return; }
    over = true; view3?.dispose();
    run.rounds = LEVELS.length; run.wins = LEVELS.length; run.losses = shifts;
    const secs = Math.round((Date.now() - t0) / 1000);
    controls.replaceChildren(run.endCard(true, `Out. ${moves} moves, ${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, "0")}.`));
  };
  const forward = () => step(VEC[facing()][0], VEC[facing()][1]);
  const back = () => step(-VEC[facing()][0], -VEC[facing()][1]);
  const turn = (d: number) => { if (!over && !paused) { turns += d; draw(); sound.click(); } };
  const ping = () => {
    if (over || paused || pingsLeft === 0) return;
    const targets = exitOpen() ? [exit] : shards;
    const routes = targets.map((c) => shortestPath(g, me, c)).filter((r): r is [number, number][] => !!r);
    if (!routes.length) return;
    const best = routes.sort((a, b) => a.length - b.length)[0];
    pingsLeft -= 1; clearPing();
    lit = best.slice(1, 10);
    view3?.highlight(lit); sound.reply(); draw();
    litTimer = window.setTimeout(() => { clearPing(); draw(); }, 3500);
  };
  pingBtn.addEventListener("click", ping);
  const toggleMap = () => mini?.classList.toggle("big");
  mapBtn.addEventListener("click", toggleMap);
  mini?.addEventListener("click", toggleMap);

  const controls = el("div", { class: "m-controls" }, ...(g3d
    ? [hold("turnLeft", "turn left", () => turn(-1)), hold("up", "walk forward", forward, "main"), hold("turnRight", "turn right", () => turn(1)),
       pingBtn, hold("down", "step back", back), mapBtn]
    : [hold("left", "left", () => step(-1, 0)), hold("up", "up", () => step(0, -1), "main"), hold("right", "right", () => step(1, 0)),
       pingBtn, hold("down", "down", () => step(0, 1)), el("span", {})]));
  // the menu button floats over the view (the top bar is transparent here); these sit beside it
  const top = el("div", { class: "m-top" }, el("h2", { class: "sr-only" }, "MAZE"), levelPill, shardPill, movePill, timePill);
  const root = el("div", { class: "maze-full" }, holder, top, run.line, ...(mini ? [mini] : []), banner, controls);

  const onKey = (ev: KeyboardEvent) => {
    if (!root.isConnected) { window.removeEventListener("keydown", onKey); return; }
    const k = ev.key.toLowerCase();
    const act = (view3
      ? { arrowup: forward, w: forward, arrowdown: back, s: back, arrowleft: () => turn(-1), a: () => turn(-1), arrowright: () => turn(1), d: () => turn(1) }
      : { arrowup: () => step(0, -1), w: () => step(0, -1), arrowdown: () => step(0, 1), s: () => step(0, 1),
          arrowleft: () => step(-1, 0), a: () => step(-1, 0), arrowright: () => step(1, 0), d: () => step(1, 0) } as Record<string, () => void>);
    const fn = ({ ...act, p: ping, m: toggleMap } as Record<string, () => void>)[k];
    if (fn) { ev.preventDefault(); fn(); }
  };
  window.addEventListener("keydown", onKey);
  let sx = 0, sy = 0;  // swipe on the view, for phones
  holder.addEventListener("pointerdown", (ev) => { sx = ev.clientX; sy = ev.clientY; });
  holder.addEventListener("pointerup", (ev) => {
    const dx = ev.clientX - sx, dy = ev.clientY - sy;
    if (Math.max(Math.abs(dx), Math.abs(dy)) < 18) return;
    if (view3) { if (Math.abs(dx) > Math.abs(dy)) turn(dx > 0 ? 1 : -1); else if (dy < 0) forward(); else back(); }
    else if (Math.abs(dx) > Math.abs(dy)) step(dx > 0 ? 1 : -1, 0); else step(0, dy > 0 ? 1 : -1);
  });
  const clock = window.setInterval(() => {
    if (!root.isConnected) { window.clearInterval(clock); return; }
    if (over) return;
    const secs = Math.round((Date.now() - t0) / 1000);
    timePill.textContent = `${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, "0")}`;
  }, 500);

  const body = shellWith({}, root);  // full screen: no top bar; the back button lives in the overlay
  body.classList.add("bleed-body");
  body.closest(".canvas")?.classList.add("bleed");
  startLevel();
}

export const GAME: GameDef = {
  id: "maze", title: "MAZE", goal: "Three levels. Collect every shard, then get out. The walls move.", order: 5, start,
};
