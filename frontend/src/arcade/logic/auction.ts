// Dollar auction: the pure rules. Both of the top two bidders pay their bid, only the top one gets the prize.
// Rien escalates when the director "rigs" an auction; otherwise it has a hidden limit and folds. Nothing here touches the DOM.

export const PRIZE = 100;
export const STEP = 5;
export const CEILING = 120;  // nobody may bid past this, so every auction ends
export const AUCTIONS = 3;
/** Rien's hidden limit in an auction that is not rigged: never above 60, so it never drags you past the prize. */
export const CAP_MIN = 15, CAP_MAX = 60;

export type Reply = "RAISE" | "FOLD";
export type Folder = "you" | "rien";

export const legalReply = (x: unknown): Reply | null => {
  const s = typeof x === "string" ? x.trim().toUpperCase() : "";
  return s === "RAISE" || s === "FOLD" ? s : null;
};

/** A multiple of STEP between CAP_MIN and CAP_MAX. `r` is a number in [0, 1). */
export const drawCap = (r: number): number => {
  const n = (CAP_MAX - CAP_MIN) / STEP + 1;
  return CAP_MIN + STEP * Math.min(n - 1, Math.floor(Math.max(0, r) * n));
};
/** Rien's opening bid: STEP or twice STEP. */
export const drawOpen = (r: number): number => (r < 0.5 ? STEP : 2 * STEP);

export interface Net { you: number; rien: number; sold: boolean }

/**
 * The money when `folder` walks away with `you` and `rien` on the table. A prize needs two bidders: if you fold before ever
 * bidding there is no sale, nobody gets the prize, and Rien still pays its opening bid. Otherwise both bids are paid and the
 * other side takes the prize.
 */
export function settle(you: number, rien: number, folder: Folder): Net {
  if (you === 0 || rien === 0) return { you: 0 - you, rien: 0 - rien, sold: false };  // 0 - n, so a zero bid is 0 and not -0
  return folder === "you" ? { you: -you, rien: PRIZE - rien, sold: true } : { you: PRIZE - you, rien: -rien, sold: true };
}

export interface Turn {
  /** Your bid, just placed (it is Rien's move). */
  you: number;
  /** Rien's own bid so far. */
  rien: number;
  /** The game model's suggestion if it arrived (any value; checked here). */
  model?: unknown;
  /** The director rigged this auction: Rien will not fold until the ceiling. */
  rigged: boolean;
  /** Rien's hidden limit when it is not rigged. */
  cap: number;
}

/** Rien's reply to your bid. A raise is always your bid plus STEP and never above the ceiling. */
export function rienReply({ you, rien, model, rigged, cap }: Turn): Reply {
  const next = you + STEP;
  if (next > CEILING || next <= rien) return "FOLD";  // cannot raise legally: it walks away
  if (rigged) return "RAISE";  // the cheat: it commits to the end, and you pay for every step you follow
  if (next > cap) return "FOLD";  // its limit, whatever the model says
  return legalReply(model) ?? "RAISE";
}

/** The match: you win with a positive total, or by ending ahead of Rien. */
export const matchWon = (you: number, rien: number): boolean => you > 0 || you > rien;
