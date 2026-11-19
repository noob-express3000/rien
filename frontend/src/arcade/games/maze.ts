// The hunted maze (spec .kiro/specs/hunted-maze): full screen, three levels, one door out, walls that shift on a timer and say so
// first, and hunters that are very good and play fair. The only game in the arcade that does not cheat. The rules and the hunters
// are in ../logic/hunt.ts; this file runs the clock, the controls and the screen. First person in 3D (../maze3d.ts, loaded on
// demand); flat and top-down when WebGL or motion is off.
import { el } from "../../dom";
import { shellWith } from "../../frame";
import { icon, type IconName } from "../../icon";
import { sound } from "../../sound";
import { Run, calm, type GameDef } from "../kit";
import { LEVELS, RULES, VEC, drain, exitBearing, fire, inLine, newWorld, step, tick, turn, type World } from "../logic/hunt.ts";
import type { MazeView3D } from "../maze3d.ts";  // a type only: the 3D code itself loads on demand

/** Clearing all three levels unlocks the colour themes (frame.ts reads this). */
export const CLEARED_KEY = "rien.maze";
export const mazeCleared = (): boolean => localStorage.getItem(CLEARED_KEY) === "cleared";

// 3D when the browser has WebGL and the person has not turned motion off; flat otherwise, or if the graphics give out.
let prefer2d = false;
async function load3d(): Promise<typeof import("../maze3d.ts") | null> {
  if (prefer2d || calm()) return null;
  try { const m = await import("../maze3d.ts"); return m.webglAvailable() ? m : null; } catch { return null; }
}

const TICK = 50;
const clock = (ms: number) => { const s = Math.round(ms / 1000); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };

async function start(run: Run): Promise<void> {
  run.loading();
  const g3d = await load3d();
  let level = 0, w: World = newWorld(0, Math.random), total = 0, deaths = 0, downs = 0;
  let view3: MazeView3D | null = null, flat: HTMLCanvasElement | null = null, paused = false, done = false;
  const seen = new Set<string>(), visited = new Set<string>();
  let warned: [number, number][] = [];
  const key = (x: number, y: number) => `${x},${y}`;

  // ---- the overlay (built once): top line, map, banner, warnings, controls; the view underneath changes per level
  const levelPill = el("span", { class: "pill" });
  const hpPill = el("span", { class: "pill you m-hp", role: "img" });
  const arrow = icon("up", "m-arrow");
  const doorPill = el("span", { class: "pill m-door" }, arrow, el("span", {}));
  const timePill = el("span", { class: "pill" });
  const banner = el("div", { class: "m-banner", "aria-live": "polite" });
  const hurt = el("div", { class: "m-hurt", "aria-hidden": "true" });
  const threat = el("div", { class: "m-threat", "aria-hidden": "true" });  // a red edge on the side a hunter is aiming from
  const holder = el("div", { class: "m-view" });
  const MC = 4;
  const mini = el("canvas", { class: "minimap", "aria-label": "map", role: "img" }) as HTMLCanvasElement;

  const say = (msg: string, ms = 1300) => {
    banner.textContent = msg; banner.classList.add("on");
    window.setTimeout(() => { if (banner.textContent === msg) banner.classList.remove("on"); }, ms);
  };
  const hud = () => {
    levelPill.textContent = `L${level + 1}/${LEVELS.length}`;
    levelPill.setAttribute("aria-label", `level ${level + 1} of ${LEVELS.length}`);
    hpPill.replaceChildren("HP", el("span", { class: "pips" }, ...Array.from({ length: RULES.playerHp }, (_, i) => el("i", { class: i < w.me.hp ? "on" : "" }))));
    hpPill.setAttribute("aria-label", `health ${w.me.hp} of ${RULES.playerHp}`);
    const b = exitBearing(w);
    arrow.style.transform = `rotate(${(view3 ? b.angle : Math.atan2(w.exit.x - w.me.x, -(w.exit.y - w.me.y)))}rad)`;
    (doorPill.lastChild as HTMLElement).textContent = `DOOR ${b.dist}`;
    doorPill.setAttribute("aria-label", `door ${b.dist} cells away`);
    timePill.textContent = clock(total + w.t);
  };
  const look = () => {  // what you can see from where you stand: straight lines along the corridors, for the map
    seen.add(key(w.me.x, w.me.y));
    for (const [dx, dy] of VEC) for (let k = 1; k <= RULES.sight; k++) {
      const x = w.me.x + dx * k, y = w.me.y + dy * k;
      if (w.g[y]?.[x] === undefined) break;
      seen.add(key(x, y));
      if (w.g[y][x] === 1) break;
    }
  };
  const visibleHunters = () => w.hunters.filter((h) => h.alive && inLine(w.g, w.me, h, RULES.sight));
  const drawMini = () => {
    const m = mini.getContext("2d") as CanvasRenderingContext2D;
    m.clearRect(0, 0, mini.width, mini.height);
    for (const k of seen) {
      const [x, y] = k.split(",").map(Number);
      m.fillStyle = w.g[y][x] === 1 ? "#2b3a2a" : visited.has(k) ? "#1a2419" : "#0d120d";
      m.fillRect(x * MC, y * MC, MC, MC);
    }
    m.fillStyle = "#ffb340";
    for (const [x, y] of warned) if (seen.has(key(x, y))) m.fillRect(x * MC + 1, y * MC + 1, MC - 2, MC - 2);
    m.fillRect(w.exit.x * MC - 1, w.exit.y * MC - 1, MC + 2, MC + 2);  // the door is always on the map
    m.fillStyle = "#ff3b3b";
    for (const h of visibleHunters()) m.fillRect(h.x * MC, h.y * MC, MC, MC);
    m.fillStyle = "#e4f6d8";
    m.fillRect(w.me.x * MC, w.me.y * MC, MC, MC);
    const [fx, fy] = VEC[w.me.face];
    m.fillRect(w.me.x * MC + MC / 2 - 1 + fx * MC, w.me.y * MC + MC / 2 - 1 + fy * MC, 2, 2);
  };
  const C = 14;
  const drawFlat = () => {
    if (!flat) return;
    const ctx = flat.getContext("2d") as CanvasRenderingContext2D;
    ctx.fillStyle = "#050607"; ctx.fillRect(0, 0, flat.width, flat.height);
    w.g.forEach((row, y) => row.forEach((v, x) => {
      if (v) { ctx.fillStyle = "#1f2a1e"; ctx.fillRect(x * C, y * C, C - 1, C - 1); }
      else if (visited.has(key(x, y))) { ctx.fillStyle = "#16301a"; ctx.fillRect(x * C + 5, y * C + 5, C - 10, C - 10); }
    }));
    ctx.strokeStyle = "#ffb340"; ctx.lineWidth = 2;
    for (const [x, y] of warned) ctx.strokeRect(x * C + 2, y * C + 2, C - 4, C - 4);
    ctx.fillStyle = "#ffb340"; ctx.fillRect(w.exit.x * C + 2, w.exit.y * C + 2, C - 4, C - 4);
    for (const h of w.hunters) {
      if (!h.alive) continue;
      ctx.fillStyle = h.aimAt !== null ? "#ff3b3b" : "#ffb340";
      ctx.beginPath(); ctx.arc(h.x * C + C / 2, h.y * C + C / 2, C / 2 - 2, 0, Math.PI * 2); ctx.fill();
    }
    ctx.fillStyle = "#e4f6d8"; ctx.fillRect(w.me.x * C + 3, w.me.y * C + 3, C - 6, C - 6);
    const [fx, fy] = VEC[w.me.face];
    ctx.fillRect(w.me.x * C + C / 2 - 2 + fx * (C / 2), w.me.y * C + C / 2 - 2 + fy * (C / 2), 4, 4);
  };
  /** A hunter in a clear line is aiming at you: light the edge of the screen on its side (ahead, right, behind, left). */
  const drawThreat = () => {
    const aiming = w.hunters.filter((h) => h.alive && h.aimAt !== null && inLine(w.g, h, w.me, RULES.sight));
    const sides = new Set(aiming.map((h) => {
      const abs = VEC.findIndex(([dx, dy]) => Math.sign(h.x - w.me.x) === dx && Math.sign(h.y - w.me.y) === dy);
      return view3 ? (((abs - w.me.face) % 4) + 4) % 4 : abs;
    }));
    threat.className = `m-threat${[...sides].map((s) => ` s${s}`).join("")}`;
  };
  const draw = () => {
    look();
    if (view3) {
      view3.setView(w.me.x, w.me.y, turnsShown);
      view3.setHunters(w.hunters.map((h) => ({ id: h.id, x: h.x, y: h.y, alive: h.alive,
        aim: h.aimAt === null ? 0 : Math.min(1, (w.t - h.aimFrom) / Math.max(1, h.aimAt - h.aimFrom)) })));
    } else drawFlat();
    drawMini(); drawThreat(); hud();
  };

  // the 3D camera turns by quarter turns and must not spin the long way round, so it counts turns rather than reading `face`
  let turnsShown = 0;
  const startLevel = () => {
    view3?.dispose();
    w = newWorld(level, Math.random);
    turnsShown = w.me.face;
    seen.clear(); visited.clear(); visited.add(key(w.me.x, w.me.y)); warned = [];
    view3 = g3d ? g3d.createMazeView(w.g, w.exit, () => { prefer2d = true; Run.note = "THE GRAPHICS GAVE OUT. PLAYING FLAT."; run.hooks.again(); }) : null;
    if (view3) { holder.replaceChildren(view3.canvas); flat = null; }
    else {
      flat = el("canvas", { width: w.g[0].length * C, height: w.g.length * C, class: "mazecanvas", tabindex: 0, "aria-label": "maze, seen from above" }) as HTMLCanvasElement;
      flat.dataset.mode = "2d";
      holder.replaceChildren(flat);
    }
    mini.width = w.g[0].length * MC; mini.height = w.g.length * MC;
    mini.hidden = !view3;  // the flat view is already a map
    paused = false;
    controls.replaceChildren(...pad);
    draw();
    say("FIND THE DOOR", 1800);  // the level is on the top line
  };

  // ---- what happens: the clock ticks the world; the view plays the events
  const play = () => {
    for (const e of drain(w)) {
      if (e.k === "shot") view3?.muzzle();
      else if (e.k === "hit") { view3?.hit(e.id); sound.click(); }
      else if (e.k === "down") { view3?.hit(e.id); sound.stamp(); downs += 1; }
      else if (e.k === "aim") sound.tick();
      else if (e.k === "fire" && e.hit) { hurt.classList.remove("on"); void hurt.offsetWidth; hurt.classList.add("on"); sound.sting(); }
      else if (e.k === "warn") { warned = e.cells; view3?.warn(warned); if (warned.length) say("THE WALLS ARE MOVING", 1400); }
      else if (e.k === "shift") { view3?.sync(e.changed); view3?.warn([]); warned = []; sound.tick(); }
      else if (e.k === "won") levelDone();
      else if (e.k === "lost") lost();
    }
  };
  const timer = window.setInterval(() => {
    if (!root.isConnected) { window.clearInterval(timer); window.removeEventListener("keydown", onKey); view3?.dispose(); return; }
    if (paused || done || document.hidden) return;  // a hidden tab is a paused game: nobody gets shot while away
    tick(w, TICK);
    play();
    draw();
  }, TICK);

  const levelDone = () => {
    paused = true; total += w.t; sound.stamp();
    run.rounds += 1; run.wins += 1;
    level += 1;
    if (level < LEVELS.length) { say(`LEVEL ${level} CLEAR`, 1400); window.setTimeout(() => { if (root.isConnected) startLevel(); }, 1400); return; }
    done = true; view3?.dispose();
    localStorage.setItem(CLEARED_KEY, "cleared");
    run.losses = deaths;
    run.say("THEMES UNLOCKED: SEE THE MENU'S SETTINGS");
    controls.replaceChildren(run.endCard(true, `Out. ${clock(total)}, ${deaths} ${deaths === 1 ? "death" : "deaths"}, ${downs} hunters down.`));
  };
  const lost = () => {
    paused = true; total += w.t; deaths += 1; run.rounds += 1; run.lastLost = true;
    say("DOWN", 1600);
    const retry = el("button", { class: "primary with-icon wide", type: "button", onclick: () => { run.retries += 1; startLevel(); } },
      icon("again"), `Retry level ${level + 1}`);
    controls.replaceChildren(el("div", { class: "endcard lost" }, el("p", { class: "verdict" },
      `They got you on level ${level + 1}. A new maze, the same hunters.`), el("div", { class: "row" }, retry)));
    retry.focus();
  };

  // ---- controls: hold to keep walking; tap to fire. The flat view moves by compass direction instead of turning.
  const act = (fn: () => void) => () => { if (!paused && !done) { fn(); draw(); } };
  const forward = act(() => { if (step(w)) { visited.add(key(w.me.x, w.me.y)); view3?.crumb(w.me.x, w.me.y); } });
  const back = act(() => { if (step(w, true)) { visited.add(key(w.me.x, w.me.y)); view3?.crumb(w.me.x, w.me.y); } });
  const spin = (d: number) => act(() => { turn(w, d); turnsShown += d; sound.click(); });
  const go = (dir: number) => act(() => { w.me.face = dir; if (step(w)) visited.add(key(w.me.x, w.me.y)); });  // flat view
  const shoot = act(() => { fire(w); play(); });
  const hold = (ic: IconName, name: string, fn: () => void, cls = "", repeat = 220) => {
    const b = el("button", { class: `tile mbtn ${cls}`.trim(), type: "button", "aria-label": name }, icon(ic));
    let t: number | undefined;
    const stop = () => { window.clearInterval(t); t = undefined; };
    b.addEventListener("pointerdown", (ev) => {
      ev.preventDefault(); fn(); stop();
      t = window.setInterval(() => { if (!b.isConnected || done) stop(); else fn(); }, repeat);
    });
    for (const e of ["pointerup", "pointerleave", "pointercancel"]) b.addEventListener(e, stop);
    b.addEventListener("click", (ev) => { if ((ev as MouseEvent).detail === 0) fn(); });  // keyboard activation
    return b;
  };
  const toggleMap = () => mini.classList.toggle("big");
  mini.addEventListener("click", toggleMap);
  const fireBtn = hold("fire", "fire", shoot, "fire", RULES.fireMs);
  const pad = g3d
    ? [hold("turnLeft", "turn left", spin(-1), "", 260), hold("up", "walk forward", forward, "main"), hold("turnRight", "turn right", spin(1), "", 260),
       fireBtn, hold("down", "step back", back), el("button", { class: "tile mbtn", type: "button", "aria-label": "bigger map", onclick: toggleMap }, icon("map"))]
    : [hold("left", "west", go(3)), hold("up", "north", go(0), "main"), hold("right", "east", go(1)),
       fireBtn, hold("down", "south", go(2)), el("span", {})];
  const controls = el("div", { class: "m-controls" }, ...pad);
  // the menu button floats over the view (the top bar is transparent here); these sit beside it
  const top = el("div", { class: "m-top" }, el("h2", { class: "sr-only" }, "MAZE"), levelPill, hpPill, doorPill, timePill);
  const root = el("div", { class: "maze-full" }, holder, hurt, threat, top, run.line, mini, banner, controls);

  const onKey = (ev: KeyboardEvent) => {
    if (!root.isConnected) { window.removeEventListener("keydown", onKey); return; }
    const k = ev.key.toLowerCase();
    const map: Record<string, () => void> = view3
      ? { arrowup: forward, w: forward, arrowdown: back, s: back, arrowleft: spin(-1), a: spin(-1), arrowright: spin(1), d: spin(1) }
      : { arrowup: go(0), w: go(0), arrowdown: go(2), s: go(2), arrowleft: go(3), a: go(3), arrowright: go(1), d: go(1) };
    const fn = { ...map, " ": shoot, f: shoot, m: toggleMap }[k];
    if (fn && !(ev.target instanceof HTMLButtonElement && (k === " " || k === "enter"))) { ev.preventDefault(); fn(); }
  };
  window.addEventListener("keydown", onKey);
  let sx = 0, sy = 0;  // swipe on the view (phones); a tap fires
  holder.addEventListener("pointerdown", (ev) => { sx = ev.clientX; sy = ev.clientY; });
  holder.addEventListener("pointerup", (ev) => {
    const dx = ev.clientX - sx, dy = ev.clientY - sy;
    if (Math.max(Math.abs(dx), Math.abs(dy)) < 18) { shoot(); return; }
    if (view3) { if (Math.abs(dx) > Math.abs(dy)) spin(dx > 0 ? 1 : -1)(); else if (dy < 0) forward(); else back(); }
    else if (Math.abs(dx) > Math.abs(dy)) go(dx > 0 ? 1 : 3)(); else go(dy > 0 ? 2 : 0)();
  });

  const body = shellWith({}, root);  // full screen: the menu button floats over the view
  body.classList.add("bleed-body");
  body.closest(".canvas")?.classList.add("bleed");
  startLevel();
}

export const GAME: GameDef = {
  id: "maze", title: "MAZE",
  goal: "Three levels. One door out. The walls move, and they hunt you. This one plays fair.", order: 5, start, fair: true,
};
