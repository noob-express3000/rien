// Rock paper scissors rules, with no DOM. The game and the level simulation (arcadesim.ts) both use these.
export const MOVES = ["ROCK", "PAPER", "SCISSORS"] as const;
/** The match ends after this many decided or drawn throws if nobody reached the target; then Rien wins. */
export const ROUND_CAP = 25;

/** True when throw `a` beats throw `b` (rock 0 beats scissors 2, paper 1 beats rock 0, scissors 2 beats paper 1). */
export const beats = (a: number, b: number): boolean => (a + 1) % 3 === b ? false : a !== b;

/** Rien's throw: on a cheat it has peeked at yours and plays the one that beats it; otherwise the model's guess, or chance. */
export function rienThrow(mine: number, cheat: boolean, predicted: number | null, rnd: () => number): number {
  if (cheat) return (mine + 1) % 3;
  return predicted !== null && predicted >= 0 && predicted < 3 ? predicted : Math.min(2, Math.floor(rnd() * 3));
}
