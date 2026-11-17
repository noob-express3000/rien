// Liar's dice. Five dice each, hidden. Bid how many of a face are on the whole table, or call the bid before yours. The game model
// sees its own dice and the bids of the round; code checks that whatever it says is a legal raise, else the plain code plays.
import { el } from "../../dom";
import { sleep } from "../../frame";
import { sound } from "../../sound";
import type { GameDef, Run } from "../kit";
import { bidText, decide, legalRaise, loseDie, raises, resolveCall, roll, START_DICE, type Bid } from "../logic/liarsdice";
import "./liarsdice.css";

// Pip cells on a 3x3 grid (row * 3 + col) for each face. The font has no die glyphs, so dice are drawn.
const PIPS: number[][] = [[], [4], [0, 8], [0, 4, 8], [0, 2, 6, 8], [0, 2, 4, 6, 8], [0, 2, 3, 5, 6, 8]];

const NS = "http://www.w3.org/2000/svg";
const node = (tag: string, attrs: Record<string, string>): SVGElement => {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  return n;
};

/** A die face 1..6, or a blank back (0). Colours come from the stylesheet so the dice follow the theme. */
function die(face: number, cls = "ld-die"): SVGSVGElement {
  const root = document.createElementNS(NS, "svg");
  root.setAttribute("viewBox", "0 0 100 100");
  root.setAttribute("class", cls);
  root.setAttribute("aria-hidden", "true");
  root.append(node("rect", { x: "4", y: "4", width: "92", height: "92", rx: "16", class: face ? "body" : "back" }));
  for (const cell of PIPS[face]) {
    root.append(node("circle", { cx: String(25 + (cell % 3) * 25), cy: String(25 + Math.floor(cell / 3) * 25), r: "9", class: "pip" }));
  }
  return root;
}

/** A drawn minus or plus: the font's own signs are tiny. */
function sign(plus: boolean): SVGSVGElement {
  const root = document.createElementNS(NS, "svg");
  root.setAttribute("viewBox", "0 0 40 40");
  root.setAttribute("class", "ld-sign");
  root.setAttribute("aria-hidden", "true");
  root.append(node("rect", { x: "6", y: "17", width: "28", height: "6" }));
  if (plus) root.append(node("rect", { x: "17", y: "6", width: "6", height: "28" }));
  return root;
}

// Short fixed lines (cold, dry, nothing about the person, no advice, no facts). The model's own `line` is shown by `opp.take()`.
const WHEN_IT_WINS = ["Count them.", "Noted.", "As expected.", "Again."];
const WHEN_YOU_WIN = ["Lucky count.", "Noted.", "Hm."];
const pick = (xs: string[]) => xs[Math.floor(Math.random() * xs.length)];

function start(run: Run): void {
  const opp = run.opponent();
  let you = START_DICE, rien = START_DICE;
  let mine: number[] = [], theirs: number[] = [];
  let prev: Bid | null = null;
  let bids: Array<{ by: "you" | "rien"; bid: Bid }> = [];
  let opener: "you" | "rien" = Math.random() < 0.5 ? "you" : "rien";
  let next: { mine: number[]; theirs: number[] } = { mine: [], theirs: [] };
  let over = false;

  const stage = el("div", { class: "ld" });
  const ctl = el("div", { class: "ld-ctl" });
  const status = el("p", { class: "ld-status", "aria-live": "polite" });

  const total = () => you + rien;
  const alive = () => stage.isConnected && !over;  // the player may have left for the arcade while a timer ran

  // ---- score: dice left, drawn as pips (run.round() redraws the kit's own pills, so this runs after every round)
  const paint = () => {
    const fill = (pill: HTMLElement, who: string, n: number) => pill.replaceChildren(document.createTextNode(who),
      el("span", { class: "pips", "aria-label": `${n} dice left` }, ...Array.from({ length: START_DICE }, (_, i) => el("i", { class: i < n ? "on" : "" }))));
    fill(run.you, "YOU", you);
    fill(run.rien, "RIEN", rien);
  };

  // ---- the table
  /** `reveal` shows Rien's dice and marks the ones that count toward the called face. */
  const table = (label: string, bigBid: Bid | null, reveal = false) => {
    const row = (who: string, dice: number[], faceUp: boolean, n: number) => el("div", { class: "ld-row" },
      el("span", { class: "ld-who" }, who),
      el("div", { class: "ld-dice" }, ...(faceUp ? dice : Array.from({ length: n }, () => 0)).map((d) => {
        const hit = reveal && prev && d === prev.face;
        const s = die(d);
        if (reveal) s.classList.add(hit ? "hit" : "miss");
        return s;
      })));
    stage.replaceChildren(
      row("RIEN", theirs, reveal, rien),
      el("div", { class: "ld-bid" },
        el("span", { class: "ld-label" }, label),
        el("div", { class: "ld-big", "aria-label": bigBid ? `${bigBid.count} of face ${bigBid.face}` : "no bid yet" },
          bigBid ? el("span", { class: "n" }, String(bigBid.count)) : null,
          die(bigBid ? bigBid.face : 0, "ld-die ld-bigdie")),  // no bid yet: a blank die
        el("div", { class: "ld-trail" }, ...bids.slice(-6).map((b) => el("span", { class: b.by }, bidText(b.bid)))),
        status),
      row("YOU", mine, true, you));
  };

  // ---- the player's input: a stepper for the count and six dice for the face
  const controls = (enabled: boolean) => {
    const opts = raises(prev, total());
    const minCount = opts.length ? opts[0].count : total();
    let count = opts.length ? opts[0].count : 1, face = opts.length ? opts[0].face : 1;
    const allowed = (f: number) => legalRaise(prev, { count, face: f }, total());
    const draw = () => {
      const num = el("span", { class: "ld-count", "aria-live": "polite" }, String(count));
      const step = (d: number) => el("button", { class: "ld-step", type: "button", disabled: !enabled || !opts.length ||
        count + d < minCount || count + d > total(), "aria-label": d < 0 ? "fewer dice" : "more dice", onclick: () => {
        count += d;
        if (!allowed(face)) face = [1, 2, 3, 4, 5, 6].find(allowed) ?? face;  // keep the pair a legal raise
        sound.click(); draw();
      } }, sign(d > 0));
      const faces = el("div", { class: "ld-faces" }, ...[1, 2, 3, 4, 5, 6].map((f) => el("button", {
        class: `ld-face${f === face ? " on" : ""}`, type: "button", disabled: !enabled || !allowed(f), "aria-label": `face ${f}`,
        "aria-pressed": String(f === face), onclick: () => { face = f; sound.click(); draw(); } }, die(f))));
      const canBid = enabled && opts.length > 0 && legalRaise(prev, { count, face }, total());
      const bid = el("button", { class: "primary cta ld-bid-btn", type: "button", disabled: !canBid, onclick: () => submit({ count, face }) },
        `BID ${count}x${face}`);
      const call = el("button", { class: "ld-call", type: "button", disabled: !enabled || !prev, onclick: () => resolve("you") }, "CALL");
      ctl.replaceChildren(
        el("div", { class: "ld-stepper" }, step(-1), num, step(1)), faces, el("div", { class: "ld-actions" }, bid, call));
    };
    draw();
  };

  // ---- the turns
  const stateForModel = () => ({
    history: bids.slice(-30).map((b) => bidText(b.bid)), hand: theirs.map(String),  // its dice, never yours
    wins: you, losses: rien,  // dice left: you, then it
  });

  /** Mark a new round: dice are rolled ahead (so the model can be asked while the last result is read). */
  const prepare = (who: "you" | "rien") => {
    opener = who;
    next = { mine: roll(you, Math.random), theirs: roll(rien, Math.random) };
    if (who === "rien") opp.ask({ history: [], hand: next.theirs.map(String), wins: you, losses: rien });  // while the result is read
  };

  const beginRound = () => {
    ({ mine, theirs } = next);
    prev = null; bids = [];
    status.textContent = "";
    if (opener === "rien") void rienTurn(); else yourTurn();
  };

  const yourTurn = () => {
    table(prev ? "RIEN BID" : "YOU OPEN", prev);
    status.textContent = prev ? "Raise it, or call it." : "";
    controls(true);
  };

  const submit = (bid: Bid) => {
    if (!alive() || !legalRaise(prev, bid, total())) return;  // never trust the UI state: check the rule again
    sound.click();
    prev = bid; bids.push({ by: "you", bid });
    void rienTurn();
  };

  async function rienTurn(): Promise<void> {
    table(bids.length ? "YOU BID" : "RIEN OPENS", prev);
    status.textContent = "RIEN THINKS";
    controls(false);
    if (prev) opp.ask(stateForModel());  // asked as soon as it is its turn; the beat below is the only wait
    if (!run.calm()) await sleep(600 + Math.random() * 300);
    if (!alive()) return;
    const peek = prev && run.cheats() ? mine : null;  // the director: one look at your dice, for the call only
    const d = decide(theirs, total(), prev, opp.take(), peek, Math.random);
    if (d.call) { resolve("rien"); return; }
    prev = d.bid; bids.push({ by: "rien", bid: d.bid });
    yourTurn();
  }

  function resolve(caller: "you" | "rien"): void {
    if (!alive() || !prev) return;
    const bid = prev;
    const r = resolveCall(bid, mine, theirs, caller);
    const youLose = r.loser === "you";
    if (youLose) you = loseDie(you); else rien = loseDie(rien);
    run.round(!youLose);
    paint();
    const word = r.found === 1 ? "is" : "are";
    status.textContent = `${r.found} ${word} showing. The bid was ${bid.count}. ${youLose ? "You lose a die." : "Rien loses a die."}`;
    table(caller === "you" ? "YOU CALLED" : "RIEN CALLED", bid, true);
    status.classList.toggle("lost", youLose);
    if (youLose) run.say(pick(WHEN_IT_WINS)); else if (Math.random() < 0.5) run.say(pick(WHEN_YOU_WIN));
    if (you === 0 || rien === 0) {
      over = true;
      controls(false);
      run.end(rien === 0, rien === 0 ? "Its last die is gone. You won." : "Your last die is gone. It won.");
      return;
    }
    prepare(r.loser);  // whoever lost a die opens the next round
    ctl.replaceChildren(el("button", { class: "primary cta wide", type: "button", onclick: () => { sound.click(); status.classList.remove("lost"); beginRound(); } }, "NEXT ROUND"));
  }

  paint();
  run.play(run.hud, stage, ctl);
  paint();
  prepare(opener);
  beginRound();
}

export const GAME: GameDef = {
  id: "liarsdice", title: "LIAR'S DICE", goal: "Outbid it or call it. Ones are plain.", group: "games", order: 40, start,
};
