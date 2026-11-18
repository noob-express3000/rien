// The arcade kit. Every game is one module in ./games/ exporting `GAME: GameDef`; it gets a `Run` with the score, the director,
// the game-model opponent and one shared layout. Rules (spec .kiro/specs/arcade-expansion): unfair by design, always winnable,
// persistence pays; the game model sees game moves only; nothing here needs the agreement, so no game may persuade the player
// about anything outside the game or profile them beyond their play.
import { api, type GameMove, type GameParams, type GameState, type Saved } from "../api";
import { el } from "../dom";
import { at, openMenu, shellWith } from "../frame";
import { icon } from "../icon";
import { sound } from "../sound";

export interface GameDef {
  id: string;
  title: string;
  /** One short line for the start card. */
  goal: string;
  /** Position in the menu's ARCADE list. */
  order: number;
  /** Make it harder or easier than the server's baseline (rounds to win, cheat odds). Persistence must still win. */
  tweak?(p: GameParams): void;
  start(run: Run): void | Promise<void>;
}

/** What happens around a game: the plain arcade, or the campaign (which swaps the end buttons and collects habits). There is
 *  no "back": the menu is the way out of every screen. */
export interface RunHooks {
  again(): void;
  /** Buttons on the end card; the default is Again and back to the arcade. */
  endButtons?(won: boolean): HTMLElement[];
  onEnd?(won: boolean, run: Run): void;
}

export const calm = (): boolean =>
  document.documentElement.classList.contains("reduce-motion") || window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export class Run {
  static note: string | null = null;  // shown once on the next game, for example after the graphics gave out
  static take(): string | null { const n = Run.note; Run.note = null; return n; }
  wins = 0; losses = 0; rounds = 0; retries = 0; acts = 0; lastLost = false;
  readonly ticker: string[] = [];
  /** Lines for the campaign's case file: how you PLAY ("Opens with rock"), never anything about you. */
  readonly habits: string[] = [];
  private readonly t0 = Date.now();
  private recorded = false;
  private need = 0;
  /** What Rien says, and when it cheats: one quiet line under the score, never an instruction. */
  readonly line = el("p", { class: "director", "aria-live": "polite" }, Run.take() ?? "");
  readonly you = el("span", { class: "pill you" }, "YOU 0");
  readonly rien = el("span", { class: "pill rien" }, "RIEN 0");
  readonly hud = el("div", { class: "hud" }, this.you, this.rien);
  private foot: HTMLElement | null = null;

  /** `ss` is the session the game runs under: the live chat (results go into its reveal) or the arcade-only session. */
  constructor(readonly def: GameDef, readonly p: GameParams, readonly ss: Saved, readonly hooks: RunHooks) {}

  say(msg: string): void {
    this.ticker.push(msg); this.line.textContent = msg;
    if (this.ticker.length > 30) this.ticker.shift();
  }
  habit(text: string): void { if (!this.habits.includes(text)) this.habits.push(text); }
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
  /** True when the director cheats this time. The odds fall with every round played after a loss (`round`). */
  cheats(): boolean { const c = Math.random() < this.p.cheat; if (c) { this.acts += 1; this.say("DIRECTOR: ADJUSTING"); } return c; }
  /** Call once per finished round. A round played after a loss is grit, and each one makes the director less sure. */
  round(won: boolean): void {
    this.rounds += 1;
    if (this.lastLost) { this.retries += 1; this.p.cheat = Math.max(0, this.p.cheat - this.p.decay); if (this.p.cheat === 0) this.say("DIRECTOR: LOSING INTEREST"); }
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
      el("div", { class: "g-head" }, el("h2", { class: "g-title" }, this.def.title), hud, this.line),
      el("div", { class: "g-stage" }, stage),
      this.foot);
    // with a pad, a wide window puts the controls beside the play area (see "games fit the window" in styles.css)
    body.classList.add("game", controls ? "has-pad" : "no-pad");
    return body;
  }

  /** Record the result (once) and return the end card. */
  endCard(won: boolean, msg: string): HTMLElement {
    if (!this.recorded) {
      this.recorded = true;
      void this.record(won);
      this.hooks.onEnd?.(won, this);
    }
    const buttons = this.hooks.endButtons?.(won) ?? [
      el("button", { class: "primary with-icon", type: "button", onclick: () => this.hooks.again() }, icon("again"), "Again")];
    return el("div", { class: `endcard ${won ? "won" : "lost"}` }, el("p", { class: "verdict" }, msg), el("div", { class: "row" }, ...buttons));
  }
  /** Record the result and put the end card where the controls were. */
  end(won: boolean, msg: string): void {
    const card = this.endCard(won, msg);
    if (this.foot) this.foot.replaceChildren(card);
  }

  private async record(won: boolean): Promise<void> {
    const cap = (n: number) => Math.min(200, Math.max(0, Math.round(n)));  // the server bounds every number
    await api.gameResult(this.ss, { game: this.def.id, won, rounds: cap(this.rounds), wins: cap(this.wins), losses: cap(this.losses),
      retries_after_loss: cap(this.retries), director_acts: cap(this.acts),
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

/** Every game starts on its own card: the title, one line, START. */
export function intro(def: GameDef, begin: () => void): void {
  at("ARCADE", `game:${def.id}`);
  shellWith({}, el("div", { class: "gamecard" }, el("h2", {}, def.title), el("p", { class: "goal" }, def.goal),
    el("button", { class: "primary cta", type: "button", onclick: () => { sound.click(); begin(); } }, "START")));
}

export const toArcade = (): void => openMenu("ARCADE");
