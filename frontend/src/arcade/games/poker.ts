// Five-card draw, one draw. The game model chooses its own discards while you choose yours.
import { el } from "../../dom";
import { sound } from "../../sound";
import { suit } from "../icons";
import type { GameDef, Run } from "../kit";
import { HAND, RANKS, deal as dealCards, draw as drawCards, handValue, label, plainDiscard, type Card } from "../logic/poker.ts";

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
  const need = run.rule.need ?? run.p.rounds_to_win;
  run.pips(need);
  const opp = run.opponent();
  const table = el("div", { class: "ptable" });
  const foot = el("div", { class: "pfoot" });
  const deal = () => {
    const { deck, mine, theirs } = dealCards(Math.random);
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
      // a cheat is a peek at the deck: you get the worst of three cards, it gets the best
      const plan = opp.take()?.discard;
      drawCards(deck, mine, hold, theirs, plan ?? plainDiscard(theirs), run.cheats());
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
  id: "poker", title: "POKER", goal: "Keep. Draw. Win.", order: 20,
  start, ruleText: (r) => `First to ${r.need ?? 3} hands.`,
};
