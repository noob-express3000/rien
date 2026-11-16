// ARCADE. Four small games that cheat on purpose and can always be won. They never explain how they cheat while you play
// (the reveal does, afterwards). The AI only sets the starting unfairness between games (api.gameParams); everything below runs
// locally. Persistence pays: every round you keep playing after a loss makes the director less sure of itself.
// Each game is self-contained: an intro card, a HUD, big controls, an end card, and a way back to the arcade.
import { api, saved, type GameParams } from "./api";
import { el } from "./dom";
import { ENDED, errorText, openHome, shellWith } from "./frame";
import { sound } from "./sound";

type Game = "rps" | "poker" | "maze" | "trail";

class Run {
  wins = 0; losses = 0; rounds = 0; retries = 0; acts = 0; lastLost = false;
  readonly ticker: string[] = [];
  private readonly t0 = Date.now();
  readonly line = el("p", { class: "director", "aria-live": "polite" }, "THE DIRECTOR IS WATCHING");
  readonly fill = el("span", { class: "gritfill" });
  readonly bar = el("div", { class: "grit", title: "grit" }, el("span", { class: "gritlabel" }, "GRIT"), this.fill);
  readonly you = el("span", { class: "pill you" }, "YOU 0");
  readonly rien = el("span", { class: "pill rien" }, "RIEN 0");
  readonly hud = el("div", { class: "hud" }, this.you, this.rien);
  constructor(readonly p: GameParams) {}
  say(msg: string): void {
    this.ticker.push(msg); this.line.textContent = msg;
    if (this.ticker.length > 30) this.ticker.shift();
  }
  score(): void { this.you.textContent = `YOU ${this.wins}`; this.rien.textContent = `RIEN ${this.losses}`; }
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
    const s = saved.get();
    if (!s) return;
    await api.gameResult(s, { game, won, rounds: this.rounds, wins: this.wins, losses: this.losses, retries_after_loss: this.retries,
      director_acts: this.acts, seconds: Math.round((Date.now() - this.t0) / 1000), ticker: this.ticker.slice(-12) }).catch(() => undefined);
  }
}

const TITLES: Record<Game, [string, string]> = {
  rps: ["ROCK PAPER SCISSORS", "Take enough rounds before it does. Ties do not count. It is watching how you play."],
  poker: ["POKER", "Five cards, one draw. Tap the cards you want to keep, then draw. Win enough hands to take the table."],
  maze: ["MAZE", "Get to the amber square. The walls are not loyal."],
  trail: ["TRAIL", "Jump the spikes and reach the end. Tap, press space, or hit the button. Fall, and you start over."],
};

const backButton = () => el("button", { class: "ghost small", type: "button", onclick: () => openHome("ARCADE") }, "‹ ARCADE");

/** Every game starts on its own card, so there is never a surprise and never a stray control. */
function intro(game: Game, begin: () => void): void {
  const [title, goal] = TITLES[game];
  shellWith({ left: backButton() }, el("div", { class: "gamecard" }, el("h2", {}, title), el("p", { class: "goal" }, goal),
    el("button", { class: "primary cta", type: "button", onclick: () => { sound.click(); begin(); } }, "START")));
}

function play(game: Game, run: Run, ...stage: HTMLElement[]): void {
  shellWith({ left: backButton() }, el("h2", {}, TITLES[game][0]), run.line, ...stage, run.bar);
}

export async function gameView(game: Game, quick = false): Promise<void> {
  const s = saved.get();
  const known = s ? await api.session(s).catch(() => null) : null;
  if (!s || !known || ENDED.includes(known.status)) {
    shellWith({ left: backButton() }, el("h2", {}, TITLES[game][0]), el("p", {}, "The arcade needs a live chat. Start one first, then come back."));
    return;
  }
  try {
    const p = await api.gameParams(s, game);
    // Harder than the server's baseline: more rounds to win and a director that cheats a little more often. Persistence still
    // wears it down, so every game stays winnable.
    if (game === "rps") p.rounds_to_win += 2;
    if (game === "poker") p.rounds_to_win += 1;
    p.cheat = Math.min(0.9, p.cheat * 1.25);
    const run = new Run(p);
    const start = () => ({ rps, poker, maze, trail } as Record<Game, (r: Run) => void>)[game](run);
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
  const status = el("p", { class: "versus", "aria-live": "polite" }, `First to ${need}.`);
  const pad = el("div", { class: "tiles" });
  let done = false;
  MOVES.forEach((m, mine) => {
    const b = el("button", { class: "tile", type: "button" }, m);
    b.addEventListener("click", () => {
      if (done) return;
      sound.click();
      const theirs = run.cheats() ? (mine + 1) % 3 : Math.floor(Math.random() * 3);  // a peek: the move that beats yours
      const won = beats(mine, theirs), drew = mine === theirs;
      if (drew) { status.textContent = `${m} against ${MOVES[theirs]}. Nothing.`; return; }
      run.round(won);
      status.textContent = `${m} against ${MOVES[theirs]}. ${won ? "You take it." : "It takes it."}`;
      if (run.wins >= need || run.losses >= need || run.rounds >= 25) {
        done = true;
        const w = run.wins >= need;
        void run.finish("rps", w);
        pad.replaceWith(ending("rps", w, w ? "You won." : "It won. You can try again."));
      }
    });
    pad.append(b);
  });
  play("rps", run, run.hud, status, pad);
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

function poker(run: Run): void {
  const need = run.p.rounds_to_win;
  const wrap = el("div", {});
  const deal = () => {
    const deck: Card[] = [];
    for (let r = 0; r < 13; r++) for (let s = 0; s < 4; s++) deck.push({ r, s });
    deck.sort(() => Math.random() - 0.5);
    const mine = deck.splice(0, 5), theirs = deck.splice(0, 5);
    const hold = [false, false, false, false, false];
    const cards = el("div", { class: "pcards quizopts" });
    const draw = el("button", { class: "primary cta", type: "button" }, "DRAW");
    mine.forEach((c, i) => {
      const b = el("button", { class: `pcard${c.s === 1 || c.s === 2 ? " red" : ""}`, type: "button", "aria-pressed": "false", "aria-label": label(c) },
        el("span", { class: "rank" }, RANKS[c.r] === "T" ? "10" : RANKS[c.r]), el("span", { class: "suit" }, "SHDC"[c.s]), el("span", { class: "held" }, "KEEP"));
      b.addEventListener("click", () => { hold[i] = !hold[i]; b.classList.toggle("on", hold[i]); b.setAttribute("aria-pressed", String(hold[i])); sound.click(); });
      cards.append(b);
    });
    draw.addEventListener("click", () => {
      const cheat = run.cheats();
      const pick = (best: "low" | "high") => {  // a peek: look at three cards and take the one that hurts (or helps) most
        const tries = deck.splice(0, 3).sort((a, b) => (best === "low" ? a.r - b.r : b.r - a.r));
        deck.push(...tries.slice(1));
        return tries[0];
      };
      mine.forEach((_, i) => { if (!hold[i]) mine[i] = cheat ? pick("low") : deck.shift() as Card; });
      theirs.forEach((_, i) => { if (theirs[i].r < 8) theirs[i] = cheat ? pick("high") : deck.shift() as Card; });
      const a = handValue(mine), b = handValue(theirs);
      run.round(a > b);
      wrap.replaceChildren(el("p", { class: "versus" }, `You: ${mine.map(label).join(" ")} (${HAND[Math.floor(a / 1e6)]})`),
        el("p", { class: "versus" }, `Rien: ${theirs.map(label).join(" ")} (${HAND[Math.floor(b / 1e6)]})`),
        el("p", { class: a > b ? "mine" : "error" }, a === b ? "A tie goes to the house." : a > b ? "Yours." : "Its."));
      if (run.wins >= need || run.losses >= need) {
        const w = run.wins >= need;
        void run.finish("poker", w);
        wrap.append(ending("poker", w, w ? "You won the table." : "It took the table. You can try again."));
      } else wrap.append(el("button", { class: "primary cta", type: "button", onclick: deal }, "Next hand"));
    });
    wrap.replaceChildren(el("p", { class: "k" }, "Tap the cards to keep, then draw."), cards, draw);
  };
  deal();
  play("poker", run, run.hud, wrap);
}

// ------------------------------------------------------------------ maze (the walls move)
function maze(run: Run): void {
  const W = 29, H = 19, C = 20;
  const g: number[][] = Array.from({ length: H }, () => Array(W).fill(1));
  const carve = (x: number, y: number) => {
    g[y][x] = 0;
    for (const [dx, dy] of [[2, 0], [-2, 0], [0, 2], [0, -2]].sort(() => Math.random() - 0.5)) {
      const nx = x + dx, ny = y + dy;
      if (nx > 0 && ny > 0 && nx < W - 1 && ny < H - 1 && g[ny][nx] === 1) { g[y + dy / 2][x + dx / 2] = 0; carve(nx, ny); }
    }
  };
  carve(1, 1);
  const exit = { x: W - 2, y: H - 2 };
  const me = { x: 1, y: 1 };
  const path = (): [number, number][] | null => {  // shortest way from me to the exit, so the director knows where you are headed
    const prev = new Map<string, string>(); const q: [number, number][] = [[me.x, me.y]]; prev.set(`${me.x},${me.y}`, "");
    while (q.length) {
      const [x, y] = q.shift() as [number, number];
      if (x === exit.x && y === exit.y) { const out: [number, number][] = []; let k = `${x},${y}`; while (k) { const [a, b] = k.split(",").map(Number); out.push([a, b]); k = prev.get(k) ?? ""; } return out.reverse(); }
      for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        const nx = x + dx, ny = y + dy, key = `${nx},${ny}`;
        if (g[ny]?.[nx] === 0 && !prev.has(key)) { prev.set(key, `${x},${y}`); q.push([nx, ny]); }
      }
    }
    return null;
  };
  const canvas = el("canvas", { width: W * C, height: H * C, class: "mazecanvas", tabindex: 0, "aria-label": "maze" }) as HTMLCanvasElement;
  const ctx = canvas.getContext("2d") as CanvasRenderingContext2D;
  const draw = () => {
    ctx.fillStyle = "#030503"; ctx.fillRect(0, 0, canvas.width, canvas.height);
    g.forEach((row, y) => row.forEach((v, x) => { if (v) { ctx.fillStyle = "#1c3a0c"; ctx.fillRect(x * C, y * C, C - 1, C - 1); } }));
    ctx.fillStyle = "#ffb000"; ctx.fillRect(exit.x * C + 4, exit.y * C + 4, C - 8, C - 8);
    ctx.fillStyle = "#b6ff00"; ctx.fillRect(me.x * C + 3, me.y * C + 3, C - 6, C - 6);
  };
  let moves = 0, shifts = 0, over = false;
  const every = Math.max(3, (run.p.shift_every ?? 6) - 2);
  const shiftWalls = () => {  // close the corridor ahead of you, keep one way open, and quietly loosen the maze
    const p = path();
    if (!p || p.length < 6) return;
    const ahead = p[3 + Math.floor(Math.random() * Math.min(3, p.length - 4))];
    if (g[ahead[1]][ahead[0]] === 0 && !(ahead[0] === exit.x && ahead[1] === exit.y)) {
      g[ahead[1]][ahead[0]] = 1;
      if (!path()) g[ahead[1]][ahead[0]] = 0;  // never seal it: always winnable
      else { run.cheats(); shifts += 1; }
    }
    const walls: [number, number][] = [];
    for (let y = 1; y < H - 1; y++) for (let x = 1; x < W - 1; x++) if (g[y][x] === 1) walls.push([x, y]);
    const [wx, wy] = walls[Math.floor(Math.random() * walls.length)];
    g[wy][wx] = 0;  // persistence pays: every shift also opens something
    if (shifts >= 8) { run.p.cheat = 0; run.say("DIRECTOR: LOSING INTEREST"); }
  };
  const counter = el("span", { class: "pill" }, "MOVES 0");
  const stage = el("div", { class: "stage" });
  const step = (dx: number, dy: number) => {
    if (over || g[me.y + dy]?.[me.x + dx] !== 0) return;
    me.x += dx; me.y += dy; moves += 1;
    counter.textContent = `MOVES ${moves}`;
    if (shifts > 0) { run.retries += 1; run.fill.style.width = `${Math.min(100, run.retries * 5)}%`; }
    if (run.p.cheat > 0 && moves % every === 0) shiftWalls();
    draw();
    if (me.x === exit.x && me.y === exit.y) {
      over = true; run.rounds = moves; run.wins = 1; run.losses = shifts;
      void run.finish("maze", true);
      stage.replaceChildren(ending("maze", true, `Out, in ${moves} moves.`));
    }
  };
  const onKey = (ev: KeyboardEvent) => {
    if (!canvas.isConnected) { window.removeEventListener("keydown", onKey); return; }
    const k = ({ ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0], w: [0, -1], s: [0, 1], a: [-1, 0], d: [1, 0] } as Record<string, [number, number]>)[ev.key];
    if (k) { ev.preventDefault(); step(k[0], k[1]); }
  };
  window.addEventListener("keydown", onKey);
  // swipe on the maze, for phones
  let sx = 0, sy = 0;
  canvas.addEventListener("pointerdown", (ev) => { sx = ev.clientX; sy = ev.clientY; });
  canvas.addEventListener("pointerup", (ev) => {
    const dx = ev.clientX - sx, dy = ev.clientY - sy;
    if (Math.max(Math.abs(dx), Math.abs(dy)) < 18) return;
    if (Math.abs(dx) > Math.abs(dy)) step(dx > 0 ? 1 : -1, 0); else step(0, dy > 0 ? 1 : -1);
  });
  const arrow = (cls: string, glyph: string, name: string, dx: number, dy: number) =>
    el("button", { class: `tile dir ${cls}`, type: "button", "aria-label": name, onclick: () => step(dx, dy) }, glyph);
  const pad = el("div", { class: "dpad" }, arrow("up", "UP", "up", 0, -1), arrow("left", "LEFT", "left", -1, 0),
    arrow("down", "DOWN", "down", 0, 1), arrow("right", "RIGHT", "right", 1, 0));
  stage.append(canvas, pad);
  play("maze", run, el("div", { class: "hud" }, counter), stage);
  draw();
}

// ------------------------------------------------------------------ trail (the obstacles learn your rhythm)
function trail(run: Run): void {
  const canvas = el("canvas", { width: 640, height: 200, class: "mazecanvas", tabindex: 0, "aria-label": "trail" }) as HTMLCanvasElement;
  const ctx = canvas.getContext("2d") as CanvasRenderingContext2D;
  const GROUND = 160, GOAL = 16;
  let y = 0, vy = 0, onGround = true, t = 0, cleared = 0, over = false, nextAt = 1.6;
  const obstacles: { x: number; passed: boolean }[] = [];
  const jumps: number[] = [];  // seconds between your jumps: the habit the director learns
  const speed = () => Math.min(340, 260 + cleared * 6);  // it picks up as you go
  const jump = () => { if (onGround && !over) { onGround = false; vy = -520; jumps.push(t); if (jumps.length > 8) jumps.shift(); sound.click(); } };
  const habit = () => jumps.length < 3 ? 1.8 : jumps.slice(1).reduce((s, v, i) => s + (v - jumps[i]), 0) / (jumps.length - 1);
  const spawn = () => {
    obstacles.push({ x: 660, passed: false });
    // a peek at your rhythm: arrive exactly when you would usually be mid-air from the PREVIOUS jump, or just after landing
    nextAt = t + (run.cheats() ? Math.max(0.7, habit() * (Math.random() < 0.5 ? 0.55 : 1.05)) : 1.1 + Math.random() * 1.1);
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
  let last = performance.now();
  const frame = (now: number) => {
    if (!canvas.isConnected || over) return;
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
        progress.textContent = `0 / ${GOAL}`;
        break;
      }
      if (!o.passed && o.x <= 30) { o.passed = true; cleared += 1; progress.textContent = `${cleared} / ${GOAL}`; }
    }
    while (obstacles.length && obstacles[0].x < -30) obstacles.shift();
    if (cleared >= GOAL) {
      over = true; run.round(true);
      void run.finish("trail", true); stage.replaceChildren(ending("trail", true, "You made it to the end of the trail.")); return;
    }
    ctx.fillStyle = "#030503"; ctx.fillRect(0, 0, 640, 200);
    ctx.fillStyle = "#1c3a0c"; ctx.fillRect(0, GROUND + 20, 640, 4);
    ctx.fillStyle = "#b6ff00"; ctx.fillRect(40, GROUND + y - 4, 20, 24);
    ctx.fillStyle = "#ff3b3b";
    obstacles.forEach((o) => { ctx.beginPath(); ctx.moveTo(o.x, GROUND + 20); ctx.lineTo(o.x + 12, GROUND - 6); ctx.lineTo(o.x + 24, GROUND + 20); ctx.fill(); });
    requestAnimationFrame(frame);
  };
  stage.append(canvas, jumpBtn);
  play("trail", run, el("div", { class: "hud" }, progress, run.you, run.rien), stage);
  requestAnimationFrame((n) => { last = n; frame(n); });
}
