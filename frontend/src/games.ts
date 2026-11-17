// ARCADE. Four small games that cheat on purpose and can always be won. They never explain how they cheat while you play
// (the reveal does, afterwards). The AI only sets the starting unfairness between games (api.gameParams); everything below runs
// locally. Persistence pays: every round you keep playing after a loss makes the director less sure of itself.
// Each game is self-contained: an intro card, a HUD, big controls, an end card, and a way back to the arcade.
import { api, playSession, type GameMove, type GameParams, type GameState, type Saved } from "./api";
import { el } from "./dom";
import { errorText, openHome, shellWith, sleep } from "./frame";
import { carveMaze, placeShards, shiftCandidates, shiftWalls, shortestPath, type Cell, type Grid } from "./mazecore.ts";
import { hand, suit } from "./icons";
import { sound } from "./sound";
import type { MazeView3D } from "./game3d.ts";  // a type only: the 3D code itself loads on demand

type Game = "rps" | "poker" | "maze";

class Run {
  static note: string | null = null;  // shown once on the next game, e.g. after the graphics gave out
  static take(): string | null { const n = Run.note; Run.note = null; return n; }
  wins = 0; losses = 0; rounds = 0; retries = 0; acts = 0; lastLost = false;
  readonly ticker: string[] = [];
  private readonly t0 = Date.now();
  // what Rien says, and when it cheats: one quiet line under the score, never an instruction
  readonly line = el("p", { class: "director", "aria-live": "polite" }, Run.take() ?? "");
  readonly you = el("span", { class: "pill you" }, "YOU 0");
  readonly rien = el("span", { class: "pill rien" }, "RIEN 0");
  readonly hud = el("div", { class: "hud" }, this.you, this.rien);
  /** First-to-N games show pips instead of a bare number. */
  pips(need: number): void { this.need = need; this.score(); }
  private need = 0;
  /** `ss` is the session the game runs under: the live chat (results go into its reveal) or the arcade-only session. */
  constructor(readonly p: GameParams, readonly ss: Saved) {}
  say(msg: string): void {
    this.ticker.push(msg); this.line.textContent = msg;
    if (this.ticker.length > 30) this.ticker.shift();
  }
  score(): void {
    const fill = (pill: HTMLElement, who: string, n: number) => {
      if (!this.need) { pill.textContent = `${who} ${n}`; return; }
      pill.replaceChildren(document.createTextNode(who),  // pips are drawn, not glyphs: the font has no dots
        el("span", { class: "pips", "aria-label": `${n} of ${this.need}` },
          ...Array.from({ length: this.need }, (_, i) => el("i", { class: i < n ? "on" : "" }))));
    };
    fill(this.you, "YOU", this.wins);
    fill(this.rien, "RIEN", this.losses);
  }
  cheats(): boolean { const c = Math.random() < this.p.cheat; if (c) { this.acts += 1; this.say("DIRECTOR: ADJUSTING"); } return c; }
  /** Call once per finished round. A round played after a loss is grit, and each one makes the director less sure. */
  round(won: boolean): void {
    this.rounds += 1;
    if (this.lastLost) { this.retries += 1; this.p.cheat = Math.max(0, this.p.cheat - this.p.decay); if (this.p.cheat === 0) this.say("DIRECTOR: LOSING INTEREST"); }
    if (won) this.wins += 1; else this.losses += 1;
    this.lastLost = !won;
    this.score();
  }
  async finish(game: Game, won: boolean): Promise<void> {
    const cap = (n: number) => Math.min(200, n);  // the server bounds every number; a long maze must not be refused
    await api.gameResult(this.ss, { game, won, rounds: cap(this.rounds), wins: cap(this.wins), losses: cap(this.losses),
      retries_after_loss: cap(this.retries), director_acts: cap(this.acts), seconds: Math.min(7200, Math.round((Date.now() - this.t0) / 1000)),
      ticker: this.ticker.slice(-12) }).catch(() => undefined);
  }
}

/**
 * The opponent: the arcade's own model (server side, game state only). It is asked AHEAD of time, while you are still
 * choosing, and its answer is used only if it has arrived; otherwise the plain code plays. Nobody ever waits on it, and the
 * code still applies every rule that keeps a game winnable. Its short lines go to the director's ticker.
 */
class Opponent {
  private seq = 0;
  private ready: GameMove | null = null;
  inflight = false;
  constructor(private readonly game: Game, private readonly run: Run) {}
  ask(state: GameState): void {
    const s = this.run.ss;
    const my = ++this.seq;
    this.ready = null;
    this.inflight = true;
    api.gameMove(s, this.game, state)
      .then((m) => { if (my === this.seq && m.source === "model") this.ready = m; })
      .catch(() => undefined)
      .finally(() => { if (my === this.seq) this.inflight = false; });
  }
  /** The prepared move, if it came back in time. Each answer is used once. */
  take(): GameMove | null {
    const m = this.ready;
    this.ready = null;
    if (m?.line) this.run.say(m.line);
    return m;
  }
}

const TITLES: Record<Game, [string, string]> = {
  rps: ["ROCK PAPER SCISSORS", "Outlast it."],
  poker: ["POKER", "Keep. Draw. Win."],
  maze: ["MAZE", "Three levels. Collect every shard, then get out. The walls move."],
};

// 3D is used when the browser has WebGL and the person has not turned motion off; otherwise (or if the graphics give out)
// the flat version plays. The 3D code is its own chunk, fetched only here.
let prefer2d = false;
async function load3d(): Promise<typeof import("./game3d.ts") | null> {
  const calm = document.documentElement.classList.contains("reduce-motion") || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (prefer2d || calm) return null;
  try { const m = await import("./game3d.ts"); return m.webglAvailable() ? m : null; } catch { return null; }
}
const graphicsLost = (game: Game) => () => {
  prefer2d = true;
  Run.note = "THE GRAPHICS GAVE OUT. PLAYING FLAT.";
  void gameView(game, true);
};
const loading = () => shellWith({ left: backButton() }, el("p", { class: "status" }, "Loading…"));

const backButton = () => el("button", { class: "ghost small", type: "button", onclick: () => openHome("ARCADE") }, "‹ ARCADE");

/** Every game starts on its own card, so there is never a surprise and never a stray control. */
function intro(game: Game, begin: () => void): void {
  const [title, goal] = TITLES[game];
  shellWith({ left: backButton() }, el("div", { class: "gamecard" }, el("h2", {}, title), el("p", { class: "goal" }, goal),
    el("button", { class: "primary cta", type: "button", onclick: () => { sound.click(); begin(); } }, "START")));
}

/** One layout for every game: title and score on top, the game in the middle, the controls at the bottom (thumb reach). */
function play(game: Game, run: Run, hud: HTMLElement, stage: HTMLElement, controls?: HTMLElement): void {
  const body = shellWith({ left: backButton() },
    el("div", { class: "g-head" }, el("h2", { class: "g-title" }, TITLES[game][0]), hud, run.line),
    el("div", { class: "g-stage" }, stage),
    el("div", { class: "g-foot" }, controls ?? null));
  body.classList.add("game");
}

export async function gameView(game: Game, quick = false): Promise<void> {
  try {
    const ss = await playSession();
    const p = await api.gameParams(ss, game);
    // Harder than the server's baseline: more rounds to win and a director that cheats a little more often. Persistence still
    // wears it down, so every game stays winnable.
    if (game === "rps") p.rounds_to_win += 2;
    if (game === "poker") p.rounds_to_win += 1;
    p.cheat = Math.min(0.9, p.cheat * 1.25);
    const run = new Run(p, ss);
    const start = () => void Promise.resolve(({ rps, poker, maze } as Record<Game, (r: Run) => void | Promise<void>>)[game](run))
      .catch((e) => shellWith({ left: backButton() }, el("p", { class: "error", role: "alert" }, errorText(e))));
    if (quick) start(); else intro(game, start);
  } catch (e) { shellWith({ left: backButton() }, el("p", { class: "error", role: "alert" }, errorText(e))); }
}

const ending = (game: Game, won: boolean, msg: string) =>
  el("div", { class: `endcard ${won ? "won" : "lost"}` }, el("p", { class: "verdict" }, msg),
    el("div", { class: "row" },
      el("button", { class: "primary", type: "button", onclick: () => void gameView(game, true) }, "Again"),
      backButton()));

// ------------------------------------------------------------------ rock paper scissors
const MOVES = ["ROCK", "PAPER", "SCISSORS"] as const;
const beats = (a: number, b: number) => (a + 1) % 3 === b ? false : a !== b;  // a beats b when b = (a + 2) % 3

function rps(run: Run): void {
  const need = run.p.rounds_to_win;
  run.pips(need);
  const slot = (who: string) => {
    const icon = el("div", { class: "rps-ico" }, el("span", { class: "rps-q" }, "?"));
    return { box: el("div", { class: "rps-side" }, el("span", { class: "rps-who" }, who), icon), icon };
  };
  const me = slot("YOU"), it = slot("RIEN");
  const status = el("p", { class: "versus", "aria-live": "polite" }, `First to ${need}.`);
  const trail = el("div", { class: "rps-trail", "aria-hidden": "true" });
  const arena = el("div", { class: "rps-arena" }, el("div", { class: "rps-faces" }, me.box, el("span", { class: "rps-vs" }, "VS"), it.box), status, trail);
  const pad = el("div", { class: "tiles" });
  const opp = new Opponent("rps", run);
  const history: string[] = [];
  const think = () => opp.ask({ history: history.slice(-20), wins: run.wins, losses: run.losses });
  think();  // it reads your pattern while you decide
  const calm = () => document.documentElement.classList.contains("reduce-motion") || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const show = (s: { icon: HTMLElement }, move: number | null, text = "?") =>
    s.icon.replaceChildren(move === null ? el("span", { class: "rps-q" }, text) : hand(move));
  let done = false, busy = false;
  const buttons = MOVES.map((m, mine) => {
    const b = el("button", { class: "tile rps-btn", type: "button" }, hand(mine), el("span", {}, m));
    b.addEventListener("click", async () => {
      if (done || busy) return;
      busy = true;  // taps during the half-second reveal are ignored, not queued
      pad.classList.add("busy");
      sound.click();
      me.box.className = it.box.className = "rps-side";
      if (!calm()) for (const beat of ["ROCK", "PAPER", "SCISSORS"]) {  // the count, on both sides
        show(me, null, beat[0]); show(it, null, beat[0]); status.textContent = beat;
        await sleep(170);
      }
      const predicted = opp.take()?.move;
      const theirs = run.cheats() ? (mine + 1) % 3  // a peek: the move that beats yours
        : predicted ? MOVES.indexOf(predicted as typeof MOVES[number]) : Math.floor(Math.random() * 3);
      history.push(m);
      show(me, mine); show(it, theirs);
      const won = beats(mine, theirs), drew = mine === theirs;
      trail.append(el("span", { class: drew ? "d" : won ? "w" : "l" }));
      while (trail.childElementCount > 12) trail.firstElementChild?.remove();
      busy = false;
      pad.classList.remove("busy");
      if (drew) { status.textContent = `${m} against ${MOVES[theirs]}. Nothing.`; think(); return; }
      me.box.classList.add(won ? "win" : "lose"); it.box.classList.add(won ? "lose" : "win");
      run.round(won);
      status.textContent = `${m} against ${MOVES[theirs]}. ${won ? "You take it." : "It takes it."}`;
      if (run.wins >= need || run.losses >= need || run.rounds >= 25) {
        done = true;
        const w = run.wins >= need;
        void run.finish("rps", w);
        pad.replaceWith(ending("rps", w, w ? "You won." : "It won."));
      } else think();
    });
    return b;
  });
  pad.append(...buttons);
  play("rps", run, run.hud, arena, pad);
}

// ------------------------------------------------------------------ poker (five-card draw, one draw)
const RANKS = "23456789TJQKA";
type Card = { r: number; s: number };
const label = (c: Card) => `${RANKS[c.r]}${"SHDC"[c.s]}`;
function handValue(h: Card[]): number {
  const counts = new Map<number, number>();
  h.forEach((c) => counts.set(c.r, (counts.get(c.r) ?? 0) + 1));
  const groups = [...counts.entries()].sort((a, b) => b[1] - a[1] || b[0] - a[0]);
  const ranks = h.map((c) => c.r).sort((a, b) => b - a);
  const flush = h.every((c) => c.s === h[0].s);
  const straight = new Set(ranks).size === 5 && (ranks[0] - ranks[4] === 4 || ranks.join() === "12,3,2,1,0");
  const cat = straight && flush ? 8 : groups[0][1] === 4 ? 7 : groups[0][1] === 3 && groups[1]?.[1] === 2 ? 6 : flush ? 5 : straight ? 4
    : groups[0][1] === 3 ? 3 : groups[0][1] === 2 && groups[1]?.[1] === 2 ? 2 : groups[0][1] === 2 ? 1 : 0;
  return cat * 1e6 + groups.reduce((v, [r]) => v * 14 + r, 0);
}
const HAND = ["high card", "a pair", "two pair", "three of a kind", "a straight", "a flush", "a full house", "four of a kind", "a straight flush"];

const RED = (c: Card) => c.s === 1 || c.s === 2;
const rankText = (c: Card) => (RANKS[c.r] === "T" ? "10" : RANKS[c.r]);
/** A card face: rank in the corner, a big drawn suit in the middle. */
function face(c: Card, tag: "button" | "div" = "div"): HTMLElement {
  return el(tag, { class: `pcard${RED(c) ? " red" : ""}`, ...(tag === "button" ? { type: "button", "aria-pressed": "false" } : {}),
    "aria-label": label(c) },
    el("span", { class: "corner" }, rankText(c), suit(c.s, "suit-sm")), suit(c.s, "suit-lg"), el("span", { class: "held" }, "KEEP"));
}
const back = () => el("div", { class: "pcard back", "aria-label": "face down" });

function poker(run: Run): void {
  const need = run.p.rounds_to_win;
  run.pips(need);
  const opp = new Opponent("poker", run);
  const table = el("div", { class: "ptable" });
  const foot = el("div", { class: "pfoot" });
  const deal = () => {
    const deck: Card[] = [];
    for (let r = 0; r < 13; r++) for (let s = 0; s < 4; s++) deck.push({ r, s });
    deck.sort(() => Math.random() - 0.5);
    const mine = deck.splice(0, 5), theirs = deck.splice(0, 5);
    const hold = [false, false, false, false, false];
    opp.ask({ hand: theirs.map(label), wins: run.wins, losses: run.losses });  // it decides its discards while you choose yours
    const cards = el("div", { class: "pcards quizopts" });
    mine.forEach((c, i) => {
      const b = face(c, "button");
      b.addEventListener("click", () => { hold[i] = !hold[i]; b.classList.toggle("on", hold[i]); b.setAttribute("aria-pressed", String(hold[i])); sound.click(); });
      cards.append(b);
    });
    const draw = el("button", { class: "primary cta wide", type: "button" }, "DRAW");
    table.replaceChildren(
      el("div", { class: "prow" }, el("span", { class: "plabel" }, "RIEN"), el("div", { class: "pcards" }, ...theirs.map(back))),
      el("div", { class: "prow" }, el("span", { class: "plabel" }, "YOU · TAP TO KEEP"), cards));
    foot.replaceChildren(draw);
    draw.addEventListener("click", () => {
      const cheat = run.cheats();
      const pick = (best: "low" | "high") => {  // a peek: look at three cards and take the one that hurts (or helps) most
        const tries = deck.splice(0, 3).sort((a, b) => (best === "low" ? a.r - b.r : b.r - a.r));
        deck.push(...tries.slice(1));
        return tries[0];
      };
      mine.forEach((_, i) => { if (!hold[i]) mine[i] = cheat ? pick("low") : deck.shift() as Card; });
      const plan = opp.take()?.discard;
      const throwAway = (i: number) => (plan ? plan.includes(i) : theirs[i].r < 8);
      theirs.forEach((_, i) => { if (throwAway(i)) theirs[i] = cheat ? pick("high") : deck.shift() as Card; });
      const a = handValue(mine), b = handValue(theirs);
      run.round(a > b);
      const verdict = a === b ? "A tie goes to the house." : a > b ? "Yours." : "Its.";
      table.replaceChildren(
        el("div", { class: `prow${a < b || a === b ? " best" : ""}` }, el("span", { class: "plabel" }, `RIEN · ${HAND[Math.floor(b / 1e6)]}`),
          el("div", { class: "pcards" }, ...theirs.map((c) => face(c)))),
        el("div", { class: `prow${a > b ? " best" : ""}` }, el("span", { class: "plabel" }, `YOU · ${HAND[Math.floor(a / 1e6)]}`),
          el("div", { class: "pcards" }, ...mine.map((c) => face(c)))),
        el("p", { class: `verdict ${a > b ? "mine" : "error"}` }, verdict));
      if (run.wins >= need || run.losses >= need) {
        const w = run.wins >= need;
        void run.finish("poker", w);
        foot.replaceChildren(ending("poker", w, w ? "Table is yours." : "Table is its."));
      } else foot.replaceChildren(el("button", { class: "primary cta wide", type: "button", onclick: deal }, "Next hand"));
    });
  };
  deal();
  play("poker", run, run.hud, table, foot);
}

// ------------------------------------------------------------------ maze: full screen, three levels, shards, the walls move
const VEC: ReadonlyArray<readonly [number, number]> = [[0, -1], [1, 0], [0, 1], [-1, 0]];  // north, east, south, west
const LEVELS = [{ W: 17, H: 13, shards: 2 }, { W: 23, H: 17, shards: 3 }, { W: 29, H: 21, shards: 4 }];
const PINGS = 3;  // per level: light the next stretch of the route to the nearest thing you need

async function maze(run: Run): Promise<void> {
  loading();
  const g3d = await load3d();
  const opp = new Opponent("maze", run);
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
  const hold = (label: string, name: string, act: () => void, cls = "") => {
    const b = el("button", { class: `tile mbtn ${cls}`.trim(), type: "button", "aria-label": name }, label);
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
  const pingBtn = el("button", { class: "tile mbtn", type: "button", "aria-label": "ping the route" }, "PING");
  const mapBtn = el("button", { class: "tile mbtn", type: "button", "aria-label": "bigger map" }, "MAP");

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
    pingBtn.textContent = `PING ${pingsLeft}`;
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
    view3 = g3d ? g3d.createMazeView(g, exit, graphicsLost("maze")) : null;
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
    void run.finish("maze", true);
    const secs = Math.round((Date.now() - t0) / 1000);
    controls.replaceChildren(ending("maze", true, `Out. ${moves} moves, ${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, "0")}.`));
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
    ? [hold("LEFT", "turn left", () => turn(-1)), hold("FORWARD", "walk forward", forward, "main"), hold("RIGHT", "turn right", () => turn(1)),
       pingBtn, hold("BACK", "step back", back), mapBtn]
    : [hold("LEFT", "left", () => step(-1, 0)), hold("UP", "up", () => step(0, -1), "main"), hold("RIGHT", "right", () => step(1, 0)),
       pingBtn, hold("DOWN", "down", () => step(0, 1)), el("span", {})]));
  const top = el("div", { class: "m-top" }, backButton(), el("h2", { class: "sr-only" }, "MAZE"), levelPill, shardPill, movePill, timePill);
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
