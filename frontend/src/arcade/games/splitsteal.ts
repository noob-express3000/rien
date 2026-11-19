// Split or steal: a repeated prisoner's dilemma. Both pick in secret, then reveal. Rien builds trust, then betrays when it predicts
// you will keep trusting. The game model reads your picks while you decide; the director's cheat is a peek at your pick.
import { el } from "../../dom";
import { sleep } from "../../frame";
import { sound } from "../../sound";
import type { GameDef, Run } from "../kit";
import { finished, legalPick, payoff, ROUND_CAP, rienMove, type Pick } from "../logic/splitsteal";
import "./splitsteal.css";

const NS = "http://www.w3.org/2000/svg";
/** Drawn, not typed: the retro font has no symbol glyphs. A coin cut in two for SPLIT, a sack for STEAL. */
function icon(p: Pick): SVGSVGElement {
  const s = document.createElementNS(NS, "svg");
  s.setAttribute("viewBox", "0 0 100 100"); s.setAttribute("class", "ss-svg"); s.setAttribute("aria-hidden", "true");
  const paths = p === "SPLIT"
    ? ["M44 12a38 38 0 0 0 0 76z", "M56 12a38 38 0 0 1 0 76z"]
    : ["M50 34c-26 4-34 24-30 42 3 12 14 16 30 16s27-4 30-16c4-18-4-38-30-42z", "M36 14h28l-6 20H42z"];
  for (const d of paths) { const n = document.createElementNS(NS, "path"); n.setAttribute("d", d); n.setAttribute("fill", "currentColor"); s.append(n); }
  return s;
}

const BETRAYED = ["Trust is cheap.", "You kept trusting.", "Noted."];  // fixed, cold, about the game only

function start(run: Run): void {
  const target = run.p.rounds_to_win;
  const pill = (cls: string, text: string) => el("span", { class: `pill ${cls}` }, text);
  const you = pill("you", "YOU 0"), rien = pill("rien", "RIEN 0"), round = pill("", `ROUND 1/${ROUND_CAP}`);
  const hud = el("div", { class: "hud" }, you, rien, round);
  let ys = 0, rs = 0;
  const slot = (who: string) => {
    const art = el("div", { class: "ss-art" }, el("span", { class: "ss-q" }, "?"));
    const gain = el("span", { class: "ss-gain" }, "");
    return { box: el("div", { class: "ss-side" }, el("span", { class: "ss-who" }, who), art, gain), art, gain };
  };
  const me = slot("YOU"), it = slot("RIEN");
  const status = el("p", { class: "versus ss-status", "aria-live": "polite" }, `First to ${target}, or best of ${ROUND_CAP} rounds.`);
  const stage = el("div", { class: "ss-stage" }, el("div", { class: "ss-faces" }, me.box, it.box), status);
  const pad = el("div", { class: "ss-pad" });
  const opp = run.opponent();
  const mine: Pick[] = [];
  let prevRien: Pick | null = null, busy = false, done = false, betrayals = 0;
  const think = () => { if (mine.length) opp.ask({ history: mine.slice(-20), wins: Math.min(ys, 200), losses: Math.min(rs, 200) }); };

  const choose = async (p: Pick) => {
    if (busy || done) return;
    busy = true; pad.classList.add("busy"); sound.click();
    me.art.replaceChildren(el("i", { class: "ss-lock" })); it.art.replaceChildren(el("span", { class: "ss-q" }, "?"));
    me.gain.textContent = it.gain.textContent = "";
    if (!run.calm()) { status.textContent = "Both locked in."; await sleep(500); }
    // round one is cheated only from level 2 (there is nothing to read yet, so the cheat is a plain peek)
    const firstRound = !!run.rule.firstRound;
    const peek = (mine.length || firstRound) && run.cheats() ? p : null;
    const theirs = rienMove({ history: mine, model: legalPick(opp.take()?.move), peek, firstRound }, prevRien);
    const [a, b] = payoff(p, theirs);
    mine.push(p); prevRien = theirs; ys += a; rs += b;
    me.art.replaceChildren(icon(p)); it.art.replaceChildren(icon(theirs));
    me.gain.textContent = `+${a}`; it.gain.textContent = `+${b}`;
    you.textContent = `YOU ${ys}`; rien.textContent = `RIEN ${rs}`;
    const betrayed = p === "SPLIT" && theirs === "STEAL";
    run.round(a >= b);  // a round is lost when you were robbed; everything else is a round you kept
    if (betrayed) { betrayals += 1; run.say(BETRAYED[betrayals % BETRAYED.length]); }
    status.textContent = betrayed ? "You split. It stole." : p === "STEAL" && theirs === "SPLIT" ? "You stole. It split."
      : p === "SPLIT" ? "Both split." : "Both stole.";
    round.textContent = `ROUND ${Math.min(mine.length + 1, ROUND_CAP)}/${ROUND_CAP}`;
    const over = finished(ys, rs, mine.length, target);
    busy = false; pad.classList.remove("busy");
    if (over) {
      done = true;
      const won = over === "you";
      pad.replaceWith(run.endCard(won, won ? `You won, ${ys} to ${rs}.` : ys === rs ? `Tied at ${ys}. Ties go to Rien.` : `It won, ${rs} to ${ys}.`));
    } else think();
  };
  for (const p of ["SPLIT", "STEAL"] as const) {
    const b = el("button", { class: "tile ss-btn", type: "button" }, icon(p), el("span", {}, p));
    b.addEventListener("click", () => void choose(p));
    pad.append(b);
  }
  run.play(hud, stage, pad);
}

export const GAME: GameDef = {
  id: "splitsteal", title: "SPLIT OR STEAL", goal: "Trust it, or take it.", order: 30,
  ruleText: (r) => (r.firstRound ? "It may cheat from round one." : "Round one is clean."),
  start,
};
