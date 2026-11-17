// Five-card draw, one draw. The game model chooses its own discards while you choose yours.
import { el } from "../../dom";
import { sound } from "../../sound";
import { suit } from "../icons";
import type { GameDef, Run } from "../kit";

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

const RED = (c: Card) => c.s === 1 || c.s === 2;
const rankText = (c: Card) => (RANKS[c.r] === "T" ? "10" : RANKS[c.r]);
/** A card face: rank in the corner, a big drawn suit in the middle. */
function face(c: Card, tag: "button" | "div" = "div"): HTMLElement {
  return el(tag, { class: `pcard${RED(c) ? " red" : ""}`, ...(tag === "button" ? { type: "button", "aria-pressed": "false" } : {}),
    "aria-label": label(c) },
    el("span", { class: "corner" }, rankText(c), suit(c.s, "suit-sm")), suit(c.s, "suit-lg"), el("span", { class: "held" }, "KEEP"));
}
const back = () => el("div", { class: "pcard back", "aria-label": "face down" });

function start(run: Run): void {
  const need = run.p.rounds_to_win;
  run.pips(need);
  const opp = run.opponent();
  const table = el("div", { class: "ptable" });
  const foot = el("div", { class: "pfoot" });
  const deal = () => {
    const deck: Card[] = [];
    for (let r = 0; r < 13; r++) for (let s = 0; s < 4; s++) deck.push({ r, s });
    deck.sort(() => Math.random() - 0.5);
    const mine = deck.splice(0, 5), theirs = deck.splice(0, 5);
    const hold = [false, false, false, false, false];
    opp.ask({ hand: theirs.map(label), wins: run.wins, losses: run.losses });  // it decides its discards while you choose yours
    const cards = el("div", { class: "pcards quizopts" });
    mine.forEach((c, i) => {
      const b = face(c, "button");
      b.addEventListener("click", () => { hold[i] = !hold[i]; b.classList.toggle("on", hold[i]); b.setAttribute("aria-pressed", String(hold[i])); sound.click(); });
      cards.append(b);
    });
    const draw = el("button", { class: "primary cta wide", type: "button" }, "DRAW");
    table.replaceChildren(
      el("div", { class: "prow" }, el("span", { class: "plabel" }, "RIEN"), el("div", { class: "pcards" }, ...theirs.map(back))),
      el("div", { class: "prow" }, el("span", { class: "plabel" }, "YOU · TAP TO KEEP"), cards));
    foot.replaceChildren(draw);
    draw.addEventListener("click", () => {
      const cheat = run.cheats();
      const pick = (best: "low" | "high") => {  // a peek: look at three cards and take the one that hurts (or helps) most
        const tries = deck.splice(0, 3).sort((a, b) => (best === "low" ? a.r - b.r : b.r - a.r));
        deck.push(...tries.slice(1));
        return tries[0];
      };
      mine.forEach((_, i) => { if (!hold[i]) mine[i] = cheat ? pick("low") : deck.shift() as Card; });
      const plan = opp.take()?.discard;
      const throwAway = (i: number) => (plan ? plan.includes(i) : theirs[i].r < 8);
      theirs.forEach((_, i) => { if (throwAway(i)) theirs[i] = cheat ? pick("high") : deck.shift() as Card; });
      const a = handValue(mine), b = handValue(theirs);
      run.round(a > b);
      const verdict = a === b ? "A tie goes to the house." : a > b ? "Yours." : "Its.";
      table.replaceChildren(
        el("div", { class: `prow${a < b || a === b ? " best" : ""}` }, el("span", { class: "plabel" }, `RIEN · ${HAND[Math.floor(b / 1e6)]}`),
          el("div", { class: "pcards" }, ...theirs.map((c) => face(c)))),
        el("div", { class: `prow${a > b ? " best" : ""}` }, el("span", { class: "plabel" }, `YOU · ${HAND[Math.floor(a / 1e6)]}`),
          el("div", { class: "pcards" }, ...mine.map((c) => face(c)))),
        el("p", { class: `verdict ${a > b ? "mine" : "error"}` }, verdict));
      if (run.wins >= need || run.losses >= need) {
        const w = run.wins >= need;
        foot.replaceChildren(run.endCard(w, w ? "Table is yours." : "Table is its."));
      } else foot.replaceChildren(el("button", { class: "primary cta wide", type: "button", onclick: deal }, "Next hand"));
    });
  };
  deal();
  run.play(run.hud, table, foot);
}

export const GAME: GameDef = {
  id: "poker", title: "POKER", goal: "Keep. Draw. Win.", group: "games", order: 20,
  tweak: (p) => { p.rounds_to_win += 1; }, start,
};
