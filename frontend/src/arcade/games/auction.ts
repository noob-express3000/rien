// Dollar auction. A 100-point prize, bids in fixed steps, and BOTH of the top two bidders pay what they bid. Rien escalates
// (when the director rigs the auction) to drag you past the prize: the sunk-cost trap. Walking away before you bid always wins.
import { el } from "../../dom";
import { sleep } from "../../frame";
import { sound } from "../../sound";
import type { GameDef, Run } from "../kit";
import { AUCTIONS, CEILING, drawCap, drawOpen, matchWon, PRIZE, rienReply, settle, STEP, type Folder } from "../logic/auction";
import "./auction.css";

const signed = (n: number): string => (n > 0 ? `+${n}` : `${n}`);
const FOLDS = ["It does not tire.", "Walk away, then.", "Noted."];  // fixed, cold, about the game only

function start(run: Run): void {
  const pill = (cls: string, text: string) => el("span", { class: `pill ${cls}` }, text);
  const youP = pill("you", "YOU 0"), rienP = pill("rien", "RIEN 0"), lotP = pill("", `PRIZE 1/${AUCTIONS}`);
  const hud = el("div", { class: "hud" }, youP, rienP, lotP);
  const num = (cls: string) => el("span", { class: `au-bid ${cls}` }, "0");
  const youBid = num("you"), rienBid = num("rien");
  const side = (who: string, n: HTMLElement) => el("div", { class: "au-side" }, el("span", { class: "au-who" }, who), n, el("span", { class: "au-paid" }, "bid"));
  const info = el("p", { class: "au-info", "aria-live": "polite" }, "");
  const trail = el("p", { class: "au-trail", "aria-hidden": "true" }, "");
  const stage = el("div", { class: "au-stage" }, el("p", { class: "au-prize" }, `PRIZE ${PRIZE}`),
    el("div", { class: "au-sides" }, side("YOU", youBid), side("RIEN", rienBid)), info, trail);
  const pad = el("div", { class: "au-pad" });
  const opp = run.opponent();
  let youTot = 0, rienTot = 0, lot = 0, deepest = 0, dragged = 0;
  let you = 0, rien = 0, cap = 0, rigged: boolean | null = null, busy = false;
  let tokens: string[] = [];

  const draw = () => {
    youBid.textContent = String(you); rienBid.textContent = String(rien);
    trail.textContent = tokens.length ? `BIDS ${tokens.map((t) => t.slice(1)).slice(-8).join(" ")}` : "";
  };
  const think = () => {  // Rien answers a raise before you make it: ask as if you do, use it only if you do
    const next = rien + STEP;
    if (next <= CEILING) opp.ask({ history: [...tokens, `Y${next}`].slice(-20), candidates: [next, rien, STEP, PRIZE], wins: run.wins, losses: run.losses });
  };

  const turn = () => {
    const next = rien + STEP, can = next <= CEILING;
    const foldNet = settle(you, rien, "you");
    info.textContent = `Fold now: you ${signed(foldNet.you)}, Rien ${signed(foldNet.rien)}.${you === 0 ? " Nobody gets the prize." : ""}`;
    const bid = el("button", { class: "primary cta au-bid-btn", type: "button", disabled: !can }, `BID ${next}`);
    const fold = el("button", { class: "tile au-fold", type: "button" }, `FOLD ${signed(foldNet.you)}`);
    bid.addEventListener("click", () => void raise());
    fold.addEventListener("click", () => void finish("you"));
    pad.replaceChildren(fold, bid);
    think();
  };

  const raise = async () => {
    if (busy) return;
    busy = true; sound.click();
    you = rien + STEP; tokens.push(`Y${you}`); draw();
    if (rigged === null) rigged = run.cheats();  // decided once per auction, and only if you actually enter it
    if (!run.calm()) { info.textContent = "Rien looks at the bids."; pad.classList.add("busy"); await sleep(450); pad.classList.remove("busy"); }
    const model = opp.take()?.move;
    busy = false;
    if (rienReply({ you, rien, model, rigged, cap }) === "RAISE") {
      rien = you + STEP; tokens.push(`R${rien}`); deepest = Math.max(deepest, rien); draw(); turn();
    } else void finish("rien");
  };

  const finish = (folder: Folder) => {
    const n = settle(you, rien, folder);
    youTot += n.you; rienTot += n.rien;
    const won = n.you > n.rien;
    run.round(won);
    if (you >= 3 * STEP && folder === "you") dragged += 1;  // you bid on, then folded
    if (!n.sold) { info.textContent = `You never bid, so nobody gets the prize. You 0, Rien ${signed(n.rien)}.`; run.habit("Walks away before bidding"); }
    else if (folder === "rien") info.textContent = `Rien folds. The prize is yours. You ${signed(n.you)}, Rien ${signed(n.rien)}.`;
    else { info.textContent = `You fold. Rien takes the prize. You ${signed(n.you)}, Rien ${signed(n.rien)}.`; run.say(FOLDS[lot % FOLDS.length]); }
    if (n.sold && folder === "you" && you >= 3 * STEP) run.habit("Keeps bidding after it has paid");
    youP.textContent = `YOU ${signed(youTot)}`; rienP.textContent = `RIEN ${signed(rienTot)}`;
    if (lot + 1 >= AUCTIONS) {
      const w = matchWon(youTot, rienTot);
      const card = run.endCard(w, w ? `You win: ${signed(youTot)} to ${signed(rienTot)}.` : `Rien wins: ${signed(rienTot)} to ${signed(youTot)}.`);
      card.querySelector(".verdict")?.after(el("p", { class: "au-trap" },
        "The trap is sunk cost: bidding more only because you have already paid. It is also called escalation of commitment."
        + (dragged || deepest > PRIZE ? " Rien used it on you." : "")));
      pad.replaceChildren(card);
    } else pad.replaceChildren(el("button", { class: "primary cta wide", type: "button", onclick: () => { lot += 1; open(); } }, "NEXT PRIZE"));
  };

  const open = () => {
    you = 0; rien = drawOpen(Math.random()); cap = drawCap(Math.random()); rigged = null; tokens = [`R${rien}`];
    lotP.textContent = `PRIZE ${lot + 1}/${AUCTIONS}`;
    draw(); turn();
  };
  open();
  run.play(hud, stage, pad);
}

export const GAME: GameDef = {
  id: "auction", title: "DOLLAR AUCTION", goal: "Both top bids pay. Only one gets the 100.", group: "odd", order: 120, start,
};
