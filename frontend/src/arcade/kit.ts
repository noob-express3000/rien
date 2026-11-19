// The arcade kit. Every game is one module in ./games/ exporting `GAME: GameDef`; it gets a `Run` with the score, the director,
// the game-model opponent and one shared layout. Rules: unfair by design, and the cheating never fades (owner, 2026-11-18). Five
// levels per game (./logic/levels.ts): each level cheats more, and more while you are ahead; every level is measured winnable.
// The game model sees game moves only; nothing here needs the agreement, so no game may persuade the player about anything
// outside the game or profile them beyond their play. The maze is `fair`: no director, its own three levels.
import { api, type GameMove, type GameParams, type GameState, type Saved } from "../api";
import { el } from "../dom";
import { at, openMenu, shellWith } from "../frame";
import { icon } from "../icon";
import { sound } from "../sound";
import { LEVEL_COUNT, cleared, clampLevel, nextLevel, odds, parseProgress, rule, type Progress, type Rule } from "./logic/levels.ts";

const PROGRESS_KEY = "rien.levels";
/** The highest level cleared per game, in this browser. */
export const progress = (): Progress => parseProgress(localStorage.getItem(PROGRESS_KEY));
/** The level (0-based) a game opens on: the first one not cleared yet. */
export const levelFor = (game: string): number => nextLevel(progress(), game);
/** A short badge for the menu: the level you are on, or "5/5" once all five are cleared. */
export const levelBadge = (game: string): string => {
  const done = progress()[game] ?? 0;
  return done >= LEVEL_COUNT ? `${LEVEL_COUNT}/${LEVEL_COUNT}` : `L${done + 1}`;
};

export interface GameDef {
  id: string;
  title: string;
  /** One short line for the start card. */
  goal: string;
  /** Position in the menu's ARCADE list. */
  order: number;
  /** The one game with no director and no arcade levels (the maze has its own). */
  fair?: boolean;
  /** What this level asks, in a few words, for the start card ("First to 5.", "6 guesses."). */
  ruleText?(r: Rule): string;
  start(run: Run): void | Promise<void>;
}

/** What happens around a game. There is no "back": the menu is the way out of every screen. */
export interface RunHooks {
  /** Play the same level again. */
  again(): void;
  /** Play the next level (only offered after a win below the last level). */
  next(): void;
}

export const calm = (): boolean =>
  document.documentElement.classList.contains("reduce-motion") || window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export class Run {
  static note: string | null = null;  // shown once on the next game, for example after the graphics gave out
  static take(): string | null { const n = Run.note; Run.note = null; return n; }
  wins = 0; losses = 0; rounds = 0; retries = 0; acts = 0; lastLost = false;
  readonly ticker: string[] = [];
  private readonly t0 = Date.now();
  private recorded = false;
  private need = 0;
  /** What Rien says, and when it cheats: one quiet line under the score, never an instruction. */
  readonly line = el("p", { class: "director", "aria-live": "polite" }, Run.take() ?? "");
  readonly you = el("span", { class: "pill you" }, "YOU 0");
  readonly rien = el("span", { class: "pill rien" }, "RIEN 0");
  readonly hud = el("div", { class: "hud" }, this.you, this.rien);
  private foot: HTMLElement | null = null;

  /** This level's other settings (rounds to win, shots, lives, ...). */
  readonly rule: Rule;
  /** How far ahead you are, for the director (it cheats harder while you lead). Rounds won minus lost, unless a game says otherwise. */
  lead: () => number = () => this.wins - this.losses;
  private worst = 0;  // the highest odds it played at, for the record

  /**
   * `ss` is the session the game runs under: the live chat (results go into its reveal) or the arcade-only session.
   * `level` is 0-based.
   */
  constructor(readonly def: GameDef, readonly p: GameParams, readonly ss: Saved, readonly hooks: RunHooks, readonly level = 0) {
    this.level = clampLevel(level);
    this.rule = rule(def.id, this.level);
  }

  say(msg: string): void {
    this.ticker.push(msg); this.line.textContent = msg;
    if (this.ticker.length > 30) this.ticker.shift();
  }
  calm(): boolean { return calm(); }
  /** First-to-N games show drawn pips instead of a bare number. */
  pips(need: number): void { this.need = need; this.score(); }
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
  /** The odds right now: the level's own rate, plus more while you are ahead. They never fade. */
  odds(): number { return this.def.fair ? 0 : odds(this.def.id, this.level, this.lead()); }
  /** True when the director cheats this time. */
  cheats(): boolean {
    const o = this.odds();
    this.worst = Math.max(this.worst, o);
    const c = Math.random() < o;
    if (c) { this.acts += 1; this.say("DIRECTOR: ADJUSTING"); }
    return c;
  }
  /** Call once per finished round. A round played after a loss counts as grit (for the reveal); it changes nothing here. */
  round(won: boolean): void {
    this.rounds += 1;
    if (this.lastLost) this.retries += 1;
    if (won) this.wins += 1; else this.losses += 1;
    this.lastLost = !won;
    this.score();
  }
  opponent(): Opponent { return new Opponent(this.def.id, this); }

  loading(): void { shellWith({}, el("p", { class: "status" }, "Loading…")); }

  /** The one layout: title and score on top, the game in the middle, the controls at the bottom (thumb reach). */
  play(hud: HTMLElement, stage: HTMLElement, controls?: HTMLElement): HTMLElement {
    this.foot = el("div", { class: "g-foot" }, controls ?? null);
    const body = shellWith({},
      el("div", { class: "g-head" }, el("h2", { class: "g-title" }, this.def.title,
        ...(this.def.fair ? [] : [el("span", { class: "g-level" }, `LEVEL ${this.level + 1}/${LEVEL_COUNT}`)])), hud, this.line),
      el("div", { class: "g-stage" }, stage),
      this.foot);
    // with a pad, a wide window puts the controls beside the play area (see "games fit the window" in styles.css)
    body.classList.add("game", controls ? "has-pad" : "no-pad");
    return body;
  }

  /** Record the result (once), save a cleared level, and return the end card: next level, or retry. */
  endCard(won: boolean, msg: string): HTMLElement {
    if (!this.recorded) {
      this.recorded = true;
      void this.record(won);
      if (won && !this.def.fair) localStorage.setItem(PROGRESS_KEY, JSON.stringify(cleared(progress(), this.def.id, this.level)));
    }
    const n = this.level + 1, last = this.def.fair || n >= LEVEL_COUNT;
    const btn = (cls: string, ic: "again" | "play", text: string, go: () => void) =>
      el("button", { class: `${cls} with-icon`, type: "button", onclick: go }, icon(ic), text);
    const buttons = this.def.fair ? [btn("primary", "again", "Again", () => this.hooks.again())]
      : won && !last ? [btn("primary", "play", `Level ${n + 1}`, () => this.hooks.next()), btn("ghost", "again", "Again", () => this.hooks.again())]
        : won ? [btn("primary", "again", "Again", () => this.hooks.again())]
          : [btn("primary", "again", `Retry level ${n}`, () => this.hooks.again())];
    const note = this.def.fair ? null : won && last ? "All five levels cleared." : won ? `Level ${n} cleared.` : null;
    return el("div", { class: `endcard ${won ? "won" : "lost"}` }, el("p", { class: "verdict" }, msg),
      ...(note ? [el("p", { class: "level-note" }, note)] : []), el("div", { class: "row" }, ...buttons));
  }
  /** Record the result and put the end card where the controls were. */
  end(won: boolean, msg: string): void {
    const card = this.endCard(won, msg);
    if (this.foot) this.foot.replaceChildren(card);
  }

  private async record(won: boolean): Promise<void> {
    const cap = (n: number) => Math.min(200, Math.max(0, Math.round(n)));  // the server bounds every number
    await api.gameResult(this.ss, { game: this.def.id, won, rounds: cap(this.rounds), wins: cap(this.wins), losses: cap(this.losses),
      retries_after_loss: cap(this.retries), director_acts: cap(this.acts), level: this.level + 1, odds: Math.round(this.worst * 100) / 100,
      seconds: Math.min(7200, Math.round((Date.now() - this.t0) / 1000)), ticker: this.ticker.slice(-12) }).catch(() => undefined);
  }
}

/**
 * The opponent: the arcade's own model (server side, game state only). It is asked AHEAD of time, while you are still choosing,
 * and its answer is used only if it has arrived; otherwise the plain code plays. Nobody waits on it, and the code still applies
 * every rule that keeps a game winnable. Its short lines go to the director's line.
 */
export class Opponent {
  private seq = 0;
  private ready: GameMove | null = null;
  inflight = false;
  constructor(private readonly game: string, private readonly run: Run) {}
  ask(state: GameState): void {
    const my = ++this.seq;
    this.ready = null;
    this.inflight = true;
    api.gameMove(this.run.ss, this.game, state)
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

/**
 * Every game starts on its own card: the title, one line, the level, START. You can pick any level you have unlocked
 * (the first one not cleared is chosen for you).
 */
export function intro(def: GameDef, level: number, begin: (level: number) => void): void {
  at("ARCADE", `game:${def.id}`);
  const top = levelFor(def.id);
  let lv = Math.min(clampLevel(level), top);
  const name = el("p", { class: "lv-name", "aria-live": "polite" });
  const what = el("p", { class: "lv-rule" });
  const down = el("button", { class: "iconbtn", type: "button", "aria-label": "easier level" }, icon("left"));
  const up = el("button", { class: "iconbtn", type: "button", "aria-label": "harder level" }, icon("right"));
  const show = () => {
    name.textContent = `LEVEL ${lv + 1} OF ${LEVEL_COUNT}`;
    const extra = def.ruleText?.(rule(def.id, lv)) ?? "";
    what.textContent = `${extra ? `${extra} ` : ""}${lv === 0 ? "Rien cheats." : "It cheats more."} More while you are ahead.`;
    down.disabled = lv === 0; up.disabled = lv >= top;
    up.setAttribute("aria-label", lv >= top ? "harder level (clear this one first)" : "harder level");
  };
  down.addEventListener("click", () => { lv = Math.max(0, lv - 1); sound.click(); show(); });
  up.addEventListener("click", () => { lv = Math.min(top, lv + 1); sound.click(); show(); });
  show();
  const levels = def.fair ? [] : [el("div", { class: "lv-pick", role: "group", "aria-label": "Level" }, down, name, up), what];
  shellWith({}, el("div", { class: "gamecard" }, el("h2", {}, def.title), el("p", { class: "goal" }, def.goal), ...levels,
    el("button", { class: "primary cta", type: "button", onclick: () => { sound.click(); begin(lv); } }, "START")));
}

export const toArcade = (): void => openMenu("ARCADE");
