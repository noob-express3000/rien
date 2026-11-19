// The level simulation for the twelve cheating games. Each game is played by a sensible player, using the game's own rules
// modules and the same odds function the game uses (levels.ts), so a measured win rate is the rate the code really produces.
//
// The players are sensible, not perfect. Several games have a trick that always wins (never be predictable at the mimic chests,
// steal from round one in split or steal, walk away before bidding in the auction); these players do not know the trick, as most
// people at first do not. The three attention games (Rien says, don't tap, cancel) cannot be measured with a bot that never
// slips, so their player makes mistakes at fixed rates, stated below. The game model is left out (the plain code plays Rien).
//
//   node src/arcade/logic/arcadesim.ts            measured win rates per game and level, with the current ODDS
//   node src/arcade/logic/arcadesim.ts calibrate  search the base odds that hit TARGET, and print a new ODDS table
import { AUCTIONS, CEILING, STEP, drawCap, drawOpen, matchWon, rienReply, settle } from "./auction.ts";
import { N, newBoard, shoot, won as allSunk } from "./battleship.ts";
import { addLoop, begin, current, plan, press, type State } from "./cancel.ts";
import { consistentWith, guessOnce, isWin, randomCode, type Turn as CbTurn } from "./codebreaker.ts";
import { pickDuration, schedule } from "./donttap.ts";
import { guess as hmGuess, newGame as hmNew, patternOf } from "./hangman.ts";
import { EVIL, EVIL_MIN, EVIL_ODDS, LEVEL_COUNT, ODDS, RULES, STEPPED, TARGET, oddsFrom, type Rule } from "./levels.ts";
import { START_DICE, decide, holdProb, raises, resolveCall, roll, type Bid } from "./liarsdice.ts";
import { CHESTS, outcome, placeMimic, type Chest } from "./mimic.ts";
import { deal, draw, handValue, plainDiscard, sensibleHold } from "./poker.ts";
import { judge, next as rsNext, score as rsScore, start as rsStart, type Response } from "./riensays.ts";
import { ROUND_CAP as RPS_CAP, beats, rienThrow } from "./rps.ts";
import { ROUND_CAP as SS_CAP, finished, payoff, rienMove, type Pick } from "./splitsteal.ts";
import { WORDS } from "./words.ts";

export type Rnd = () => number;
/** One game, played once: `base` is the level's base odds and `rule` its other settings; it returns whether the player won. */
export type Sim = (base: number, rnd: Rnd, rule: Rule) => boolean;

export const seeded = (seed: number): Rnd => {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
};
const chance = (rnd: Rnd, base: number, lead: number) => () => rnd() < oddsFrom(base, lead);

/** Letters by how common they are in English, the order most people guess in. */
const ENGLISH = "etaoinsrhldcumfpgwybvkxjqz";

/** Split or steal: points to win (the server's rounds_to_win). */
const SS_TARGET = 15;

export const SIMS: Record<string, Sim> = {
  // a player who throws at random (nothing for a reader to learn); Rien peeks on a cheat
  rps(base, rnd, { need = 5 }) {
    let w = 0, l = 0, rounds = 0;
    while (w < need && l < need && rounds < RPS_CAP) {
      const mine = Math.floor(rnd() * 3), theirs = rienThrow(mine, chance(rnd, base, w - l)(), null, rnd);
      rounds += 1;
      if (mine === theirs) continue;
      if (beats(mine, theirs)) w += 1; else l += 1;
    }
    return w >= need;
  },
  // keeps pairs or better, else a queen or better; the dealer throws away everything below ten
  poker(base, rnd, { need = 3 }) {
    let w = 0, l = 0;
    while (w < need && l < need) {
      const { deck, mine, theirs } = deal(rnd);
      draw(deck, mine, sensibleHold(mine), theirs, plainDiscard(theirs), chance(rnd, base, w - l)());
      if (handValue(mine) > handValue(theirs)) w += 1; else l += 1;
    }
    return w >= need;
  },
  // a player who has found the trick: steal in round one, then steal back whenever Rien stole (trusting players never win this
  // game, cheating or not: Rien splits, then betrays the trust, and a tie goes to Rien). From level 2, round one can be cheated.
  splitsteal(base, rnd, { firstRound = false }) {
    const mine: Pick[] = [];
    let prev: Pick | null = null, ys = 0, rs = 0, w = 0, l = 0;
    for (;;) {
      const p: Pick = !mine.length || prev === "STEAL" ? "STEAL" : "SPLIT";
      const peek = (mine.length || firstRound) && chance(rnd, base, w - l)() ? p : null;
      const theirs = rienMove({ history: mine, peek, firstRound }, prev);
      const [a, b] = payoff(p, theirs);
      mine.push(p); prev = theirs; ys += a; rs += b;
      if (a >= b) w += 1; else l += 1;
      const over = finished(ys, rs, mine.length, SS_TARGET);
      if (over) return over === "you";
      if (mine.length > SS_CAP + 1) return false;
    }
  },
  // calls a bid that is very unlikely (under 0.2), otherwise bids what its own dice make most likely; Rien peeks at your dice on a cheat
  liarsdice(base, rnd) {
    let you = START_DICE, rien = START_DICE, w = 0, l = 0, opener: "you" | "rien" = rnd() < 0.5 ? "you" : "rien";
    while (you > 0 && rien > 0) {
      const mine = roll(you, rnd), theirs = roll(rien, rnd), total = you + rien;
      let prev: Bid | null = null, turn = opener;
      for (let steps = 0; steps < 200; steps++) {
        let call = false, bid: Bid | null = null;
        if (turn === "you") {
          if (prev && holdProb(prev, mine, rien) < 0.2) call = true;
          else {
            const opts = raises(prev, total).map((b) => ({ b, p: holdProb(b, mine, rien) })).sort((x, y) => y.p - x.p || x.b.count - y.b.count);
            if (!opts.length || (prev && opts[0].p < 0.15)) call = !!prev;
            if (!call) bid = opts[0]?.b ?? null;
            if (!call && !bid) call = true;
          }
        } else {
          const peek = prev && chance(rnd, base, w - l)() ? mine : null;
          const d = decide(theirs, total, prev, null, peek, rnd);
          call = d.call;
          if (!d.call) bid = d.bid;
        }
        if (call && prev) {
          const r = resolveCall(prev, mine, theirs, turn);
          if (r.loser === "you") { you -= 1; l += 1; } else { rien -= 1; w += 1; }
          opener = r.loser;
          break;
        }
        prev = bid; turn = turn === "you" ? "rien" : "you";
      }
    }
    return rien === 0;
  },
  // hunts on a checkerboard, then finishes every open hit; "ahead" = ships sunk
  battleship(base, rnd, { limit = 56 }) {
    const b = newBoard(rnd);
    const order = [...Array(N * N).keys()].filter((c) => ((c % N) + Math.floor(c / N)) % 2 === 0).sort(() => rnd() - 0.5);
    let shots = 0;
    const sunk = () => b.ships.filter((s) => s.sunk).length;
    const fire = (c: number) => { if (b.shots.has(c) || c < 0 || c >= N * N || shots >= limit) return; shots += 1; shoot(b, c, chance(rnd, base, sunk()), rnd); };
    const around = (c: number) => [c - 1, c + 1, c - N, c + N].filter((d) => d >= 0 && d < N * N && Math.abs((d % N) - (c % N)) <= 1);
    for (const c of order) {
      if (allSunk(b) || shots >= limit) break;
      fire(c);
      for (let more = true; more && !allSunk(b) && shots < limit;) {
        more = false;
        for (const [h, hit] of b.shots) if (hit && !b.ships.find((s) => s.sunk && s.cells.includes(h))) for (const d of around(h)) if (!b.shots.has(d)) { fire(d); more = true; }
      }
    }
    return allSunk(b);
  },
  // half the time guesses a code that still fits every clue, otherwise any code (people do not track every clue);
  // "ahead" = pegs in place on the last guess, beyond the first
  codebreaker(base, rnd, { limit = 10 }) {
    const secret = { code: randomCode(rnd) }, turns: CbTurn[] = [];
    for (let n = 0; n < limit; n++) {
      const pool = consistentWith(turns);
      const g = n === 0 ? [0, 0, 1, 1] : rnd() < 0.5 ? pool[Math.floor(rnd() * pool.length)] : randomCode(rnd);
      const lead = turns.length ? turns[turns.length - 1].fb.exact - 1 : 0;
      if (isWin(guessOnce(turns, secret, g, chance(rnd, base, lead), rnd).fb)) return true;
    }
    return false;
  },
  // half the time guesses the letter in most words still fitting, otherwise the next letter by common English frequency
  // (people do not hold the word list in their head); "ahead" = right letters minus wrong ones
  hangman(base, rnd, { limit = 8 }) {
    const g = hmNew(rnd, WORDS, limit);
    let hits = 0, misses = 0;
    for (;;) {
      const pattern = patternOf(g.word, g.guessed);
      const wrong = g.guessed.filter((c) => !g.word.includes(c));
      const fits = WORDS.filter((w) => w.length === g.length && [...w].every((c, i) => (pattern[i] === "_" ? !g.guessed.includes(c) : pattern[i] === c)) && wrong.every((c) => !w.includes(c)));
      const count = new Map<string, number>();
      for (const w of fits) for (const c of new Set(w)) if (!g.guessed.includes(c)) count.set(c, (count.get(c) ?? 0) + 1);
      const plain = ENGLISH.split("").find((c) => !g.guessed.includes(c))!;
      const pick = rnd() < 0.5 ? [...count].sort((a, b) => b[1] - a[1])[0]?.[0] ?? plain : plain;
      const r = hmGuess(g, pick, chance(rnd, base, hits - misses), rnd);
      if (r.hit) hits += 1; else misses += 1;
      if (r.won) return true;
      if (r.lost) return false;
    }
  },
  // takes the big button on a screen with chance 0.18, and on the loop (where the real button swaps sides) with 0.3; three
  // traps (the level says how many) and it stays subscribed
  cancel(base, rnd, { traps = 3 }) {
    let s: State = begin(plan(rnd, rnd() < oddsFrom(base, 0) ? 1 : 0));
    while (!s.done) {
      const step = current(s);
      if (!step) break;
      const trap = rnd() < (step.id === "loop" ? 0.3 : 0.18);
      if (!trap && step.id === "loop" && s.progress + 1 >= step.need && rnd() < oddsFrom(base, 0)) s = addLoop(s);
      s = press(s, trap ? "trap" : "exit");
      if (s.traps >= traps) return false;
    }
    return true;
  },
  // bids into every auction and follows Rien up while its own bid stays at half the prize or less
  auction(base, rnd) {
    let youTot = 0, rienTot = 0, w = 0, l = 0;
    for (let lot = 0; lot < AUCTIONS; lot++) {
      let rien = drawOpen(rnd()), you = 0;
      const cap = drawCap(rnd());
      let rigged: boolean | null = null, folder: "you" | "rien" = "you";
      for (;;) {
        const next = rien + STEP;
        if (next > CEILING || next > 50) { folder = "you"; break; }
        you = next;
        if (rigged === null) rigged = chance(rnd, base, w - l)();
        if (rienReply({ you, rien, rigged, cap }) === "RAISE") rien = you + STEP;
        else { folder = "rien"; break; }
      }
      const n = settle(you, rien, folder);
      youTot += n.you; rienTot += n.rien;
      if (n.you > n.rien) w += 1; else l += 1;
    }
    return matchWon(youTot, rienTot);
  },
  // taps a bait with chance 0.035, and the well-timed second bait the director adds with 0.15
  donttap(base, rnd, { seconds = 0 }) {
    const length = pickDuration(rnd) + seconds;
    const list = schedule(rnd, length, () => rnd() < oddsFrom(base, 0));
    for (const b of list) {
      // a bait that starts 1.2 s after another is a boost: the one meant to catch you while you look at the first
      const boosted = list.some((o) => o !== b && Math.abs(b.at - o.at - 1.2) < 0.05);
      if (rnd() < (boosted ? 0.15 : 0.035)) return false;
    }
    return true;
  },
  // gets a plain order wrong with chance 0.02 and a nasty one with 0.15; "ahead" = a point per four right, minus mistakes
  riensays(base, rnd, { need = 15 }) {
    let g = rsStart();
    while (!g.done) {
      const i = rsNext(rnd, rnd() < oddsFrom(base, Math.floor(g.right / 4) - g.mistakes));
      const slip = rnd() < (i.nasty ? 0.15 : 0.02);
      const right: Response = i.expect ?? "none";
      const r: Response = slip ? (i.expect === null ? "green" : "none") : right;
      g = rsScore(g, judge(i, r), need);
    }
    return g.won;
  },
  // a creature of mild habit: picks the same chest as last time half the time, otherwise any chest
  mimic(base, rnd, { need = 5 }) {
    const mine: Chest[] = [];
    let treasure = 0, hits = 0;
    for (;;) {
      const c = mine.length && rnd() < 0.5 ? mine[mine.length - 1] : CHESTS[Math.floor(rnd() * 3)];
      const m = placeMimic({ history: mine, cheat: chance(rnd, base, treasure - hits)(), rnd: rnd() });
      mine.push(c);
      if (c === m) hits += 1; else treasure += 1;
      const o = outcome(treasure, hits, need);
      if (o) return o === "won";
    }
  },
};

/** The win rate of `game` at base odds `base` with `rule`, over `n` seeded games (the same seeds every time, so rates compare). */
export function rate(game: string, base: number, rule: Rule = {}, n = 300, seed0 = 1): number {
  let w = 0;
  for (let i = 0; i < n; i++) if (SIMS[game](base, seeded(seed0 + i * 7919), rule)) w += 1;
  return w / n;
}

/** The measured rates for every level of a game, with the current ODDS and RULES. */
export const levelRates = (game: string, n = 300): number[] =>
  Array.from({ length: LEVEL_COUNT }, (_, i) => rate(game, ODDS[game]?.[i] ?? 0, RULES[game]?.[i] ?? {}, n));

/** The base odds (0..0.95, to 0.01) whose win rate is closest to `target`, with `rule`. Win rates fall as the odds rise. */
export function search(game: string, target: number, rule: Rule, n = 300): { base: number; rate: number } {
  let lo = 0, hi = 0.95;
  for (let k = 0; k < 9; k++) {
    const mid = (lo + hi) / 2;
    if (rate(game, mid, rule, n) > target) lo = mid; else hi = mid;
  }
  const base = Math.round(((lo + hi) / 2) * 100) / 100;
  return { base, rate: rate(game, base, rule, n) };
}

/** For an evil game: the limit (shots, guesses or lives, from `max` down to `min`) whose win rate at `base` is closest to `target`. */
export function searchLimit(game: string, target: number, base: number, max: number, min: number, n = 300): { limit: number; rate: number } {
  let best = { limit: max, rate: rate(game, base, { limit: max }, n) };
  for (let lim = max - 1; lim >= min; lim--) {
    const r = rate(game, base, { limit: lim }, n);
    if (Math.abs(r - target) < Math.abs(best.rate - target)) best = { limit: lim, rate: r };
  }
  return best;
}

const pct = (r: number) => `${(r * 100).toFixed(0)}%`;
if (process.argv[1]?.endsWith("arcadesim.ts")) {
  const games = Object.keys(SIMS);
  const n = Number(process.argv[3] ?? 300);
  if (process.argv[2] === "calibrate") {
    const odds: string[] = [], rules: string[] = [];
    for (const g of games) {
      if (EVIL.has(g)) {  // fixed odds; the limit falls until the target is met, never rising from one level to the next
        const max = RULES[g][0].limit ?? 10;
        let prev = max;
        const found = TARGET.map((t, i) => { const f = searchLimit(g, t, EVIL_ODDS[i], prev, EVIL_MIN[g] ?? 1, n); prev = f.limit; return f; });
        console.log(`${g.padEnd(12)} ${found.map((f, i) => `L${i + 1} odds ${EVIL_ODDS[i]} limit ${f.limit} -> ${pct(f.rate)}`).join("  ")}`);
        odds.push(`  ${g}: [${EVIL_ODDS.join(", ")}],`);
        rules.push(`  ${g}: [${found.map((f) => `{ limit: ${f.limit} }`).join(", ")}],`);
        continue;
      }
      if (STEPPED.has(g)) {  // hand-set odds: just report
        console.log(`${g.padEnd(12)} (stepped by hand) ${levelRates(g, n).map((r, i) => `L${i + 1} ${ODDS[g][i]} -> ${pct(r)}`).join("  ")}`);
        odds.push(`  ${g}: [${ODDS[g].join(", ")}],`);
        continue;
      }
      const found = TARGET.map((t, i) => search(g, g === "splitsteal" ? [1, 0.75, 0.6, 0.45, 0.3][i] : t, RULES[g][i], n));
      for (let i = 1; i < found.length; i++) if (found[i].base < found[i - 1].base) found[i] = { base: found[i - 1].base, rate: rate(g, found[i - 1].base, RULES[g][i], n) };
      console.log(`${g.padEnd(12)} no cheating ${pct(rate(g, 0, RULES[g][0], n))} | ${found.map((f, i) => `L${i + 1} ${f.base.toFixed(2)} -> ${pct(f.rate)}`).join("  ")}`);
      odds.push(`  ${g}: [${found.map((f) => f.base).join(", ")}],`);
    }
    console.log("\nODDS = {\n" + odds.join("\n") + "\n}");
    if (rules.length) console.log("\nRULES (evil games) =\n" + rules.join("\n"));
  } else {
    for (const g of games) console.log(`${g.padEnd(12)} ${levelRates(g, n).map((r, i) => `L${i + 1} ${pct(r)}`).join("  ")}`);
  }
}
