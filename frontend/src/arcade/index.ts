// The arcade: finds every game in ./games/ (no shared list to edit), opens one, and lists them for the menu.
import { api, playSession, type GameMove } from "../api";
import { el } from "../dom";
import { errorText, shellWith } from "../frame";
import { intro, levelFor, Run, type GameDef, type RunHooks } from "./kit";

const found = import.meta.glob<{ GAME: GameDef }>("./games/*.ts", { eager: true });
export const GAMES: GameDef[] = Object.values(found).map((m) => m.GAME).sort((a, b) => a.order - b.order);
const byId = new Map(GAMES.map((g) => [g.id, g]));

/**
 * Open a game at a level (0-based; by default the first one not cleared): its start card, then the game. `quick` skips the
 * card (Again, Retry, Next level).
 */
export async function gameView(id: string, opts: { quick?: boolean; level?: number } = {}): Promise<void> {
  const def = byId.get(id);
  if (!def) { shellWith({}, el("p", { class: "error", role: "alert" }, "No such game.")); return; }
  try {
    const ss = await playSession();
    const p = await api.gameParams(ss, id);
    const play = (level: number) => {
      const hooks: RunHooks = {
        again: () => void gameView(id, { quick: true, level }),
        next: () => void gameView(id, { quick: true, level: level + 1 }),
      };
      const run = new Run(def, p, ss, hooks, level);
      void Promise.resolve(def.start(run)).catch((e) => shellWith({}, el("p", { class: "error", role: "alert" }, errorText(e))));
    };
    const level = opts.level ?? levelFor(id);
    if (opts.quick) play(level); else intro(def, level, play);
  } catch (e) { shellWith({}, el("p", { class: "error", role: "alert" }, errorText(e))); }
}

export type { GameMove };
