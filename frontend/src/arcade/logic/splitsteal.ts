// Split or steal: the pure rules. Scoring, how Rien reads your history, and the one place where it may peek (the director's cheat).
// Kept free of the DOM so the property tests can play thousands of games against it.

export type Pick = "SPLIT" | "STEAL";
export const PICKS: readonly Pick[] = ["SPLIT", "STEAL"];
export const ROUND_CAP = 12;  // the match ends here if nobody reached the target; the higher score wins, a tie goes to Rien

/** Anything that is not exactly SPLIT or STEAL (case aside) is not a move. The server cleans too; the browser never trusts it. */
export const legalPick = (x: unknown): Pick | null => {
  const s = typeof x === "string" ? x.trim().toUpperCase() : "";
  return s === "SPLIT" || s === "STEAL" ? s : null;
};

/** Points for [you, Rien]. Both split 3 each; a lone thief takes 5 and leaves 0; both steal 1 each. */
export function payoff(you: Pick, rien: Pick): [number, number] {
  if (you === "SPLIT") return rien === "SPLIT" ? [3, 3] : [0, 5];
  return rien === "SPLIT" ? [5, 0] : [1, 1];
}

/** How likely you are to SPLIT next (0..1): your recent picks weigh most, plus what you did after your last pick before. */
export function predictSplit(history: readonly Pick[]): number {
  if (!history.length) return 0.5;
  let num = 0, den = 0;
  history.slice(-6).forEach((p, i) => { num += p === "SPLIT" ? i + 1 : 0; den += i + 1; });  // newer picks weigh more
  let habit = num / den;
  const last = history[history.length - 1];
  const after = history.slice(1).filter((_, i) => history[i] === last);  // what followed the same pick earlier
  if (after.length >= 2) habit = (habit + after.filter((p) => p === "SPLIT").length / after.length) / 2;
  return habit;
}

export interface Choice {
  /** Your earlier picks, oldest first. */
  history: readonly Pick[];
  /** The game model's suggestion, if it arrived in time (any value: it is checked here). */
  model?: unknown;
  /** Set only when the director cheats: your pick this round, seen before Rien chooses. */
  peek?: Pick | null;
  /** From level 2 the director may cheat in round one too (otherwise round one is always SPLIT). */
  firstRound?: boolean;
}

/**
 * Rien's pick. Round one is always SPLIT (trust is built first, and nothing is known to exploit), so a player who steals
 * once at the start is ahead for good. After that: a peek steals; else the model's legal suggestion; else plain code,
 * which steals when it predicts you will keep trusting (but not twice in a row, so it can look sorry).
 */
export function rienMove({ history, model, peek, firstRound = false }: Choice, prevRien: Pick | null = null): Pick {
  if (!history.length) return firstRound && peek ? "STEAL" : "SPLIT";
  if (peek) return "STEAL";
  const m = legalPick(model);
  if (m) return m;
  const last = history[history.length - 1];
  const trust = predictSplit(history);
  if (trust >= 0.6) return prevRien === "STEAL" ? "SPLIT" : "STEAL";  // betray, then look sorry for one round
  return last === "STEAL" ? "STEAL" : "SPLIT";  // answer a thief in kind, otherwise stay friendly
}

/** "you" or "rien" once the match is over, else null. A tie goes to Rien. */
export function finished(you: number, rien: number, rounds: number, target: number): "you" | "rien" | null {
  if (you < target && rien < target && rounds < ROUND_CAP) return null;
  return you > rien ? "you" : "rien";
}
