// Mimic chests: three chests, one is a mimic. When the director cheats, the game model guesses which chest you will open from your
// earlier picks and hides the mimic there. It never sees the current pick. Persistence pays: the cheat odds fall after every bite.
import { el } from "../../dom";
import { sound } from "../../sound";
import type { GameDef, Run } from "../kit";
import { CHESTS, legalChest, LIVES, outcome, placeMimic, TREASURES, type Chest } from "../logic/mimic";
import "./mimic.css";

const NS = "http://www.w3.org/2000/svg";
type Face = "closed" | "treasure" | "mimic";
/** A chest drawn in SVG (the retro font has no symbols). Open chests lift the lid and show coins or teeth. */
function chestArt(face: Face): SVGSVGElement {
  const s = document.createElementNS(NS, "svg");
  s.setAttribute("viewBox", "0 0 100 80"); s.setAttribute("class", `mc-svg ${face}`); s.setAttribute("aria-hidden", "true");
  const add = (tag: string, cls: string, attrs: Record<string, string>) => {
    const n = document.createElementNS(NS, tag);
    n.setAttribute("class", cls);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    s.append(n);
  };
  add("rect", "body", { x: "10", y: "36", width: "80", height: "40" });
  if (face === "closed") {
    add("path", "lid", { d: "M10 36Q10 12 50 12Q90 12 90 36z" });
    add("rect", "lock", { x: "44", y: "30", width: "12", height: "14" });
    return s;
  }
  add("path", "lid", { d: "M14 24Q16 4 50 2Q84 4 86 24z" });
  if (face === "treasure") for (const x of [34, 50, 66]) add("circle", "coin", { cx: String(x), cy: "44", r: "8" });
  else {
    add("path", "teeth", { d: "M14 36l9 14 9-14 9 14 9-14 9 14 9-14 9 14 9-14z" });
    add("circle", "eye", { cx: "36", cy: "62", r: "5" }); add("circle", "eye", { cx: "64", cy: "62", r: "5" });
  }
  return s;
}

const NAMES: Record<Chest, string> = { L: "LEFT", M: "MIDDLE", R: "RIGHT" };
const BITES = ["Predictable.", "Again.", "Noted."];  // fixed, cold, about the game only

function start(run: Run): void {
  const pipRow = (n: number, on: number) => el("span", { class: "pips" }, ...Array.from({ length: n }, (_, i) => el("i", { class: i < on ? "on" : "" })));
  const treasureP = el("span", { class: "pill you" }), livesP = el("span", { class: "pill rien" });
  const hud = el("div", { class: "hud" }, treasureP, livesP);
  let treasure = 0, hits = 0;
  const paint = () => {
    treasureP.replaceChildren(document.createTextNode("TREASURE"), pipRow(TREASURES, treasure));
    livesP.replaceChildren(document.createTextNode("LIVES"), pipRow(LIVES, LIVES - hits));
  };
  paint();
  const status = el("p", { class: "versus mc-status", "aria-live": "polite" }, "One of them bites.");
  const slots = CHESTS.map(() => el("div", { class: "mc-slot" }, chestArt("closed")));
  const stage = el("div", { class: "mc-stage" }, el("div", { class: "mc-row" }, ...slots), status);
  const pad = el("div", { class: "mc-pad" });
  const opp = run.opponent();
  const mine: Chest[] = [];
  let done = false;

  const next = () => {
    slots.forEach((s) => { s.className = "mc-slot"; s.replaceChildren(chestArt("closed")); });
    status.textContent = "Pick a chest.";
    opp.ask({ history: mine.slice(-20), wins: treasure, losses: hits });  // it guesses your habit while you decide
    pad.replaceChildren(...CHESTS.map((c, i) => {
      const b = el("button", { class: "tile mc-btn", type: "button" }, el("span", {}, NAMES[c]));
      b.addEventListener("click", () => pick(c, i));
      return b;
    }));
  };

  const pick = (c: Chest, i: number) => {
    if (done) return;
    done = true; sound.click();
    // hidden before your pick is counted: it can only read your PAST picks
    const mimic = placeMimic({ history: mine, cheat: run.cheats(), model: legalChest(opp.take()?.mimic), rnd: Math.random() });
    mine.push(c);
    const bitten = c === mimic;
    slots.forEach((s, j) => {
      const isMimic = CHESTS[j] === mimic;
      s.className = `mc-slot${j === i ? " chosen" : ""}${isMimic ? " is-mimic" : ""}`;
      s.replaceChildren(chestArt(isMimic ? "mimic" : j === i ? "treasure" : "closed"));
    });
    if (bitten) { hits += 1; run.say(BITES[hits % BITES.length]); } else treasure += 1;
    run.round(!bitten);
    paint();
    status.textContent = bitten ? "It was the mimic. You lose a life." : "Treasure.";
    const over = outcome(treasure, hits);
    if (over) {
      const fav = CHESTS.map((x) => mine.filter((m) => m === x).length);
      if (Math.max(...fav) > mine.length / 2 && mine.length >= 4) run.habit(`Favours the ${NAMES[CHESTS[fav.indexOf(Math.max(...fav))]].toLowerCase()} chest`);
      pad.replaceChildren(run.endCard(over === "won", over === "won" ? "You got out with the treasure." : "The mimic got you."));
    } else pad.replaceChildren(el("button", { class: "primary cta wide", type: "button", onclick: () => { done = false; next(); } }, "NEXT CHEST"));
  };
  next();
  run.play(hud, stage, pad);
}

export const GAME: GameDef = {
  id: "mimic", title: "MIMIC CHESTS", goal: "One chest bites. Pick well.", group: "odd", order: 150, start,
};
