// Mimic chests: the pure rules. Where the mimic goes (the director's cheat reads your pick history), and when the game ends.
// The mimic is placed BEFORE you pick and only from your earlier picks, so a player who varies can always get past it.

export type Chest = "L" | "M" | "R";
export const CHESTS: readonly Chest[] = ["L", "M", "R"];
export const LIVES = 3;
export const TREASURES = 5;  // open this many treasure chests before losing every life

export const legalChest = (x: unknown): Chest | null => {
  const s = typeof x === "string" ? x.trim().toUpperCase() : "";
  return s === "L" || s === "M" || s === "R" ? s : null;
};

/**
 * The chest you are most likely to pick next. Two habits count: how often you pick each chest (recent picks weigh more) and
 * which chest you picked after the same chest last time. Ties go to `rnd`, a number in [0, 1).
 */
export function predictChest(history: readonly Chest[], rnd: number): Chest {
  if (!history.length) return CHESTS[Math.min(2, Math.floor(rnd * 3))];
  const score = new Map<Chest, number>(CHESTS.map((c) => [c, 0]));
  history.forEach((c, i) => score.set(c, (score.get(c) ?? 0) + 0.85 ** (history.length - 1 - i)));
  const last = history[history.length - 1];
  history.slice(1).forEach((c, i) => { if (history[i] === last) score.set(c, (score.get(c) ?? 0) + 2); });
  const best = Math.max(...score.values());
  const top = CHESTS.filter((c) => (score.get(c) ?? 0) > best - 1e-9);
  return top[Math.min(top.length - 1, Math.floor(rnd * top.length))];
}

export interface Placement {
  /** Your earlier picks, oldest first. */
  history: readonly Chest[];
  /** The director cheats this round: the mimic goes where you are expected to pick. */
  cheat: boolean;
  /** The game model's guess of your next pick, if it arrived (any value: it is checked here). */
  model?: unknown;
  /** A number in [0, 1): the dice. */
  rnd: number;
}

/** Where the mimic hides. Without the cheat it is a plain random chest. */
export function placeMimic({ history, cheat, model, rnd }: Placement): Chest {
  if (!cheat) return CHESTS[Math.min(2, Math.floor(rnd * 3))];
  return legalChest(model) ?? predictChest(history, rnd);
}

/** "won" after enough treasure, "lost" after the last life, else null. */
export function outcome(treasure: number, hits: number, need: number = TREASURES): "won" | "lost" | null {
  if (hits >= LIVES) return "lost";
  return treasure >= need ? "won" : null;
}
