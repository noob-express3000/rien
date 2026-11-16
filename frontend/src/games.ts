// ARCADE. Four small games that cheat on purpose and can always be won. They never explain how they cheat while you play
// (the reveal does, afterwards). The AI only sets the starting unfairness between games (api.gameParams); everything below runs
// locally. Persistence pays: every round you keep playing after a loss makes the director less sure of itself.
// Each game is self-contained: an intro card, a HUD, big controls, an end card, and a way back to the arcade.
import { api, arcadeSaved, saved, type GameMove, type GameParams, type GameState, type Saved } from "./api";
import { el } from "./dom";
import { ENDED, errorText, openHome, shellWith, sleep } from "./frame";
import { carveMaze, shiftCandidates, shiftWalls, type Cell } from "./mazecore.ts";
import { hand, suit } from "./icons";
import { sound } from "./sound";
import type { TrailState } from "./game3d.ts";  // a type only: the 3D code itself loads on demand

type Game = "rps" | "poker" | "maze" | "trail";

class Run {
  static note: string | null = null;  // shown once on the next game, e.g. after the graphics gave out
  static take(): string | null { const n = Run.note; Run.note = null; return n; }
  wins = 0; losses = 0; rounds = 0; retries = 0; acts = 0; lastLost = false;
  readonly ticker: string[] = [];
  private readonly t0 = Date.now();
  // what Rien says, and when it cheats: one quiet line under the score, never an instruction
  readonly line = el("p", { class: "director", "aria-live": "polite" }, Run.take() ?? "");
  // grit: how often you came back after losing; it is what wears the director down
  readonly fill = el("span", { class: "gritfill" });
  readonly bar = el("div", { class: "grit", title: "Grit: rounds you played on after a loss" }, el("span", { class: "gritlabel" }, "GRIT"), this.fill);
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
    this.fill.style.width = `${Math.min(100, this.retries * 12.5)}%`;
    this.score();
  }
  async finish(game: Game, won: boolean): Promise<void> {
    await api.gameResult(this.ss, { game, won, rounds: this.rounds, wins: this.wins, losses: this.losses, retries_after_loss: this.retries,
      director_acts: this.acts, seconds: Math.round((Date.now() - this.t0) / 1000), ticker: this.ticker.slice(-12) }).catch(() => undefined);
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
  maze: ["MAZE", "Find the exit. The walls move."],
  trail: ["TRAIL", "Jump. Do not fall."],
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
    el("div", { class: "g-foot" }, controls ?? null, run.bar));
  body.classList.add("game");
}

/** The live chat if there is one, otherwise the arcade-only session (made on first use; no agreement needed). */
async function gameSession(): Promise<Saved> {
  const chat = saved.get();
  if (chat) {
    const known = await api.session(chat).catch(() => null);
    if (known && !ENDED.includes(known.status)) return chat;
  }
  const mine = arcadeSaved.get();
  if (mine && await api.session(mine).then(() => true).catch(() => false)) return mine;
  const made = await api.arcade();
  const fresh = { id: made.session_id, token: made.token };
  arcadeSaved.set(fresh);
  return fresh;
}

export async function gameView(game: Game, quick = false): Promise<void> {
  try {
    const ss = await gameSession();
    const p = await api.gameParams(ss, game);
    // Harder than the server's baseline: more rounds to win and a director that cheats a little more often. Persistence still
    // wears it down, so every game stays winnable.
    if (game === "rps") p.rounds_to_win += 2;
    if (game === "poker") p.rounds_to_win += 1;
    p.cheat = Math.min(0.9, p.cheat * 1.25);
    const run = new Run(p, ss);
    const start = () => void Promise.resolve(({ rps, poker, maze, trail } as Record<Game, (r: Run) => void | Promise<void>>)[game](run))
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

// ------------------------------------------------------------------ maze (the walls move)
const VEC: ReadonlyArray<readonly [number, number]> = [[0, -1], [1, 0], [0, 1], [-1, 0]];  // north, east, south, west

async function maze(run: Run): Promise<void> {
  loading();
  const g3d = await load3d();
  const W = 29, H = 19, C = 20;
  const g = carveMaze(W, H);
  const exit: Cell = { x: W - 2, y: H - 2 };
  const me: Cell = { x: 1, y: 1 };
  let turns = Math.max(0, VEC.findIndex(([dx, dy]) => g[me.y + dy]?.[me.x + dx] === 0));  // quarter turns; face an open way
  const facing = () => ((turns % 4) + 4) % 4;
  const view3 = g3d ? g3d.createMazeView(g, exit, graphicsLost("maze")) : null;

  // the flat renderer, which is also the fallback
  const flat = el("canvas", { width: W * C, height: H * C, class: "mazecanvas", tabindex: 0, "aria-label": "maze" }) as HTMLCanvasElement;
  flat.dataset.mode = "2d";
  const ctx = flat.getContext("2d") as CanvasRenderingContext2D;
  const canvas = view3 ? view3.canvas : flat;
  const draw = () => {
    if (view3) { view3.setView(me.x, me.y, turns); look(); drawMini(); return; }
    ctx.fillStyle = "#030503"; ctx.fillRect(0, 0, flat.width, flat.height);
    g.forEach((row, y) => row.forEach((v, x) => { if (v) { ctx.fillStyle = "#1c3a0c"; ctx.fillRect(x * C, y * C, C - 1, C - 1); } }));
    ctx.fillStyle = "#ffb000"; ctx.fillRect(exit.x * C + 4, exit.y * C + 4, C - 8, C - 8);
    ctx.fillStyle = "#b6ff00"; ctx.fillRect(me.x * C + 3, me.y * C + 3, C - 6, C - 6);
  };

  let moves = 0, shifts = 0, over = false;
  const every = Math.max(3, (run.p.shift_every ?? 6) - 2);
  const opp = new Opponent("maze", run);
  const recent: string[] = [];
  const doShift = () => {
    const s = shiftWalls(g, me, exit, Math.random, opp.take()?.pick ?? null);
    if (s.closed) { run.cheats(); shifts += 1; sound.tick(); }
    const changed = [s.closed, s.opened].filter((c): c is [number, number] => !!c);
    if (changed.length) view3?.sync(changed);
    if (shifts >= 8) { run.p.cheat = 0; run.say("DIRECTOR: LOSING INTEREST"); }
  };
  const counter = el("span", { class: "pill" }, "MOVES 0");
  const stage = el("div", { class: "stage maze-stage" });
  // first person only: a corner map of what you have seen (straight lines of sight from each cell you stood on)
  const MC = 5;
  const mini = view3 ? el("canvas", { width: W * MC, height: H * MC, class: "minimap", "aria-hidden": "true" }) as HTMLCanvasElement : null;
  const seen = new Set<string>();
  const look = () => {
    seen.add(`${me.x},${me.y}`);
    for (const [dx, dy] of VEC) {
      for (let k = 1; k < 30; k++) {
        const x = me.x + dx * k, y = me.y + dy * k;
        if (g[y]?.[x] === undefined) break;
        seen.add(`${x},${y}`);
        if (g[y][x] === 1) break;
      }
    }
  };
  const drawMini = () => {
    if (!mini) return;
    const m = mini.getContext("2d") as CanvasRenderingContext2D;
    m.clearRect(0, 0, mini.width, mini.height);
    for (const key of seen) {
      const [x, y] = key.split(",").map(Number);
      m.fillStyle = g[y][x] === 1 ? "#2f6a12" : "#0b1a07";
      m.fillRect(x * MC, y * MC, MC, MC);
    }
    if (seen.has(`${exit.x},${exit.y}`)) { m.fillStyle = "#ffb000"; m.fillRect(exit.x * MC, exit.y * MC, MC, MC); }
    m.fillStyle = "#d4ff4a";
    m.fillRect(me.x * MC, me.y * MC, MC, MC);
    const [fx, fy] = VEC[facing()];  // a tick for where you face
    m.fillRect(me.x * MC + MC / 2 - 1 + fx * MC, me.y * MC + MC / 2 - 1 + fy * MC, 2, 2);
  };
  const step = (dx: number, dy: number) => {
    if (over || g[me.y + dy]?.[me.x + dx] !== 0) return;
    me.x += dx; me.y += dy; moves += 1;
    counter.textContent = `MOVES ${moves}`;
    recent.push(dx > 0 ? "E" : dx < 0 ? "W" : dy > 0 ? "S" : "N");
    if (recent.length > 12) recent.shift();
    // one step before a shift, it is asked which corridor to close, so the answer is ready in time
    if (run.p.cheat > 0 && moves % every === every - 1) opp.ask({ candidates: shiftCandidates(g, me, exit), recent });
    if (shifts > 0) { run.retries += 1; run.fill.style.width = `${Math.min(100, run.retries * 5)}%`; }
    if (run.p.cheat > 0 && moves % every === 0) doShift();
    draw();
    if (me.x === exit.x && me.y === exit.y) {
      over = true; run.rounds = moves; run.wins = 1; run.losses = shifts;
      void run.finish("maze", true);
      view3?.dispose();
      pad.remove();
      stage.replaceChildren(ending("maze", true, `Out, in ${moves} moves.`));
    }
  };
  // first person: forward and back follow where you face, and you turn in quarter turns
  const forward = () => step(VEC[facing()][0], VEC[facing()][1]);
  const back = () => step(-VEC[facing()][0], -VEC[facing()][1]);
  const turn = (d: number) => { if (!over) { turns += d; draw(); sound.click(); } };

  const onKey = (ev: KeyboardEvent) => {
    if (!canvas.isConnected) { window.removeEventListener("keydown", onKey); return; }
    const k = ev.key.toLowerCase();
    if (view3) {
      const act = ({ arrowup: forward, w: forward, arrowdown: back, s: back, arrowleft: () => turn(-1), a: () => turn(-1), arrowright: () => turn(1), d: () => turn(1) } as Record<string, () => void>)[k];
      if (act) { ev.preventDefault(); act(); }
      return;
    }
    const m = ({ arrowup: [0, -1], arrowdown: [0, 1], arrowleft: [-1, 0], arrowright: [1, 0], w: [0, -1], s: [0, 1], a: [-1, 0], d: [1, 0] } as Record<string, [number, number]>)[k];
    if (m) { ev.preventDefault(); step(m[0], m[1]); }
  };
  window.addEventListener("keydown", onKey);
  // swipe on the maze, for phones
  let sx = 0, sy = 0;
  canvas.addEventListener("pointerdown", (ev) => { sx = ev.clientX; sy = ev.clientY; });
  canvas.addEventListener("pointerup", (ev) => {
    const dx = ev.clientX - sx, dy = ev.clientY - sy;
    if (Math.max(Math.abs(dx), Math.abs(dy)) < 18) return;
    if (view3) {
      if (Math.abs(dx) > Math.abs(dy)) turn(dx > 0 ? 1 : -1); else if (dy < 0) forward(); else back();
    } else if (Math.abs(dx) > Math.abs(dy)) step(dx > 0 ? 1 : -1, 0); else step(0, dy > 0 ? 1 : -1);
  });
  const arrow = (cls: string, text: string, name: string, go: () => void) =>
    el("button", { class: `tile dir ${cls}`, type: "button", "aria-label": name, onclick: go }, text);
  const pad = view3
    ? el("div", { class: "move3" }, arrow("", "LEFT", "turn left", () => turn(-1)), arrow("", "FORWARD", "forward", forward),
      arrow("", "RIGHT", "turn right", () => turn(1)), arrow("", "BACK", "step back", back))
    : el("div", { class: "dpad" }, arrow("up", "UP", "up", () => step(0, -1)), arrow("left", "LEFT", "left", () => step(-1, 0)),
      arrow("down", "DOWN", "down", () => step(0, 1)), arrow("right", "RIGHT", "right", () => step(1, 0)));
  stage.append(canvas, ...(mini ? [mini] : []));
  play("maze", run, el("div", { class: "hud" }, counter), stage, pad);
  draw();
}

// ------------------------------------------------------------------ trail (the obstacles learn your rhythm)
interface TrailView { canvas: HTMLCanvasElement; draw(s: TrailState): void; dispose(): void }

function flatTrailView(): TrailView {
  const canvas = el("canvas", { width: 640, height: 200, class: "mazecanvas", tabindex: 0, "aria-label": "trail" }) as HTMLCanvasElement;
  canvas.dataset.mode = "2d";
  const ctx = canvas.getContext("2d") as CanvasRenderingContext2D;
  const GROUND = 160;
  return {
    canvas,
    draw(s) {
      ctx.fillStyle = "#030503"; ctx.fillRect(0, 0, 640, 200);
      ctx.fillStyle = "#1c3a0c"; ctx.fillRect(0, GROUND + 20, 640, 4);
      ctx.fillStyle = "#b6ff00"; ctx.fillRect(40, GROUND + s.y - 4, 20, 24);
      ctx.fillStyle = "#ff3b3b";
      s.obstacles.forEach((o) => { ctx.beginPath(); ctx.moveTo(o.x, GROUND + 20); ctx.lineTo(o.x + 12, GROUND - 6); ctx.lineTo(o.x + 24, GROUND + 20); ctx.fill(); });
    },
    dispose() { /* nothing to release */ },
  };
}

async function trail(run: Run): Promise<void> {
  loading();
  const g3d = await load3d();
  const view: TrailView = g3d ? g3d.createTrailView(graphicsLost("trail")) : flatTrailView();
  const canvas = view.canvas;
  const GOAL = 16;
  let y = 0, vy = 0, onGround = true, t = 0, cleared = 0, over = false, nextAt = 1.6;
  const obstacles: { x: number; passed: boolean }[] = [];
  const jumps: number[] = [];  // seconds between your jumps: the habit the director learns
  const speed = () => Math.min(340, 260 + cleared * 6);  // it picks up as you go
  const jump = () => { if (onGround && !over) { onGround = false; vy = -520; jumps.push(t); if (jumps.length > 8) jumps.shift(); sound.click(); } };
  const habit = () => jumps.length < 3 ? 1.8 : jumps.slice(1).reduce((s, v, i) => s + (v - jumps[i]), 0) / (jumps.length - 1);
  const opp = new Opponent("trail", run);
  const planned: number[] = [];  // the model's next gaps, already clamped to fair limits on the server
  const replan = () => {
    if (planned.length >= 2 || opp.inflight) return;
    const m = opp.take();
    if (m?.gaps) { planned.push(...m.gaps); return; }
    const gaps = jumps.slice(1).map((v, i) => Math.round((v - jumps[i]) * 100) / 100).filter((x) => x > 0 && x <= 30);
    opp.ask({ jumps: gaps.slice(-8), wins: run.wins, losses: run.losses });
  };
  const spawn = () => {
    obstacles.push({ x: 660, passed: false });
    // a peek at your rhythm: arrive exactly when you would usually be mid-air from the PREVIOUS jump, or just after landing
    nextAt = t + (run.cheats() ? Math.max(0.7, habit() * (Math.random() < 0.5 ? 0.55 : 1.05))
      : planned.length ? (planned.shift() as number) : 1.1 + Math.random() * 1.1);
    replan();
  };
  const stage = el("div", { class: "stage" });
  const onKey = (ev: KeyboardEvent) => {
    if (!canvas.isConnected) { window.removeEventListener("keydown", onKey); return; }
    if (ev.key === " " || ev.key === "ArrowUp") { ev.preventDefault(); jump(); }
  };
  window.addEventListener("keydown", onKey);
  canvas.addEventListener("pointerdown", jump);
  const jumpBtn = el("button", { class: "tile jump", type: "button", onclick: jump }, "JUMP");
  const progress = el("span", { class: "pill" }, `0 / ${GOAL}`);
  const meter = el("div", { class: "trail-meter", "aria-hidden": "true" }, ...Array.from({ length: GOAL }, () => el("i", {})));
  const mark = (n: number) => meter.querySelectorAll("i").forEach((s, i) => s.classList.toggle("on", i < n));
  let last = performance.now();
  const frame = (now: number) => {
    if (over) return;
    if (!canvas.isConnected) { view.dispose(); return; }
    const dt = Math.min(0.05, (now - last) / 1000); last = now; t += dt;
    vy += 1500 * dt; y += vy * dt;
    if (y >= 0) { y = 0; vy = 0; onGround = true; }
    if (t >= nextAt) spawn();
    const v = speed();
    obstacles.forEach((o) => { o.x -= v * dt; });
    for (const o of obstacles) {
      if (!o.passed && o.x < 70 && o.x > 30 && y > -24) {  // hit
        run.round(false); cleared = 0; obstacles.length = 0; nextAt = t + 1.6; run.say("YOU FELL");
        run.fill.style.width = `${Math.min(100, run.retries * 12.5)}%`;
        canvas.classList.add("hit"); window.setTimeout(() => canvas.classList.remove("hit"), 220);
        progress.textContent = `0 / ${GOAL}`; mark(0);
        break;
      }
      if (!o.passed && o.x <= 30) { o.passed = true; cleared += 1; progress.textContent = `${cleared} / ${GOAL}`; mark(cleared); }
    }
    while (obstacles.length && obstacles[0].x < -30) obstacles.shift();
    if (cleared >= GOAL) {
      over = true; run.round(true);
      view.dispose();
      jumpBtn.remove();
      void run.finish("trail", true); stage.replaceChildren(ending("trail", true, "You made it.")); return;
    }
    view.draw({ y, obstacles, speed: v, t });
    requestAnimationFrame(frame);
  };
  stage.append(canvas, meter);
  play("trail", run, el("div", { class: "hud" }, progress, run.you, run.rien), stage, jumpBtn);
  requestAnimationFrame((n) => { last = n; frame(n); });
}
