// The arcade: finds every game in ./games/ (no shared list to edit), opens one, and lists them for the arcade home.
import { api, playSession, type GameMove } from "../api";
import { el } from "../dom";
import { errorText, shellWith } from "../frame";
import { intro, Run, toArcade, type GameDef, type RunHooks } from "./kit";

const found = import.meta.glob<{ GAME: GameDef }>("./games/*.ts", { eager: true });
export const GAMES: GameDef[] = Object.values(found).map((m) => m.GAME).sort((a, b) => a.order - b.order);
const byId = new Map(GAMES.map((g) => [g.id, g]));

/** Open a game: its start card, then the game. `quick` skips the card (Again). `hooks` lets the campaign take over the edges. */
export async function gameView(id: string, opts: { quick?: boolean; hooks?: Partial<RunHooks>; harder?: number } = {}): Promise<void> {
  const def = byId.get(id);
  const hooks: RunHooks = { again: () => void gameView(id, { ...opts, quick: true }), back: toArcade, ...opts.hooks };
  const back = el("button", { class: "ghost small", type: "button", onclick: () => hooks.back() }, "‹ ARCADE");
  if (!def) { shellWith({ left: back }, el("p", { class: "error", role: "alert" }, "No such game.")); return; }
  try {
    const ss = await playSession();
    const p = await api.gameParams(ss, id);
    // a little meaner than the server's baseline (hard mode: meaner still); grit still wears it to zero
    p.cheat = Math.min(0.9, p.cheat * 1.25 * (opts.harder ?? 1));
    def.tweak?.(p);
    const run = new Run(def, p, ss, hooks);
    const start = () => void Promise.resolve(def.start(run))
      .catch((e) => shellWith({ left: back }, el("p", { class: "error", role: "alert" }, errorText(e))));
    if (opts.quick) start(); else intro(def, back, start);
  } catch (e) { shellWith({ left: back }, el("p", { class: "error", role: "alert" }, errorText(e))); }
}

export type { GameMove };
