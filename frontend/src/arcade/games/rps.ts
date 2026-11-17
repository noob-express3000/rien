// Rock paper scissors. The game model predicts your next throw from your history, asked while you decide.
import { el } from "../../dom";
import { sleep } from "../../frame";
import { sound } from "../../sound";
import { hand } from "../icons";
import type { GameDef, Run } from "../kit";

const MOVES = ["ROCK", "PAPER", "SCISSORS"] as const;
const beats = (a: number, b: number) => (a + 1) % 3 === b ? false : a !== b;  // a beats b when b = (a + 2) % 3

function start(run: Run): void {
  const need = run.p.rounds_to_win;
  run.pips(need);
  const slot = (who: string) => {
    const icon = el("div", { class: "rps-ico" }, el("span", { class: "rps-q" }, "?"));
    return { box: el("div", { class: "rps-side" }, el("span", { class: "rps-who" }, who), icon), icon };
  };
  const me = slot("YOU"), it = slot("RIEN");
  const status = el("p", { class: "versus", "aria-live": "polite" }, `First to ${need}.`);
  const trail = el("div", { class: "rps-trail", "aria-hidden": "true" });
  const arena = el("div", { class: "rps-arena" }, el("div", { class: "rps-faces" }, me.box, el("span", { class: "rps-vs" }, "VS"), it.box), status, trail);
  const pad = el("div", { class: "tiles" });
  const opp = run.opponent();
  const history: string[] = [];
  const think = () => opp.ask({ history: history.slice(-20), wins: run.wins, losses: run.losses });
  think();  // it reads your pattern while you decide
  const show = (s: { icon: HTMLElement }, move: number | null, text = "?") =>
    s.icon.replaceChildren(move === null ? el("span", { class: "rps-q" }, text) : hand(move));
  let done = false, busy = false;
  const buttons = MOVES.map((m, mine) => {
    const b = el("button", { class: "tile rps-btn", type: "button" }, hand(mine), el("span", {}, m));
    b.addEventListener("click", async () => {
      if (done || busy) return;
      busy = true;  // taps during the half-second reveal are ignored, not queued
      pad.classList.add("busy");
      sound.click();
      me.box.className = it.box.className = "rps-side";
      if (!run.calm()) for (const beat of ["ROCK", "PAPER", "SCISSORS"]) {  // the count, on both sides
        show(me, null, beat[0]); show(it, null, beat[0]); status.textContent = beat;
        await sleep(170);
      }
      const predicted = opp.take()?.move;
      const theirs = run.cheats() ? (mine + 1) % 3  // a peek: the move that beats yours
        : predicted ? MOVES.indexOf(predicted as typeof MOVES[number]) : Math.floor(Math.random() * 3);
      history.push(m);
      show(me, mine); show(it, theirs);
      const won = beats(mine, theirs), drew = mine === theirs;
      trail.append(el("span", { class: drew ? "d" : won ? "w" : "l" }));
      while (trail.childElementCount > 12) trail.firstElementChild?.remove();
      busy = false;
      pad.classList.remove("busy");
      if (drew) { status.textContent = `${m} against ${MOVES[theirs]}. Nothing.`; think(); return; }
      me.box.classList.add(won ? "win" : "lose"); it.box.classList.add(won ? "lose" : "win");
      run.round(won);
      status.textContent = `${m} against ${MOVES[theirs]}. ${won ? "You take it." : "It takes it."}`;
      if (run.wins >= need || run.losses >= need || run.rounds >= 25) {
        done = true;
        // for the campaign's case file: how you throw, from your throws only
        const most = MOVES.map((mv) => history.filter((h) => h === mv).length);
        if (Math.max(...most) / history.length >= 0.45) run.habit(`Leans on ${MOVES[most.indexOf(Math.max(...most))].toLowerCase()}`);
        if (history.length >= 2 && history.every((h, i) => i === 0 || h !== history[i - 1])) run.habit("Never throws the same twice");
        const w = run.wins >= need;
        pad.replaceWith(run.endCard(w, w ? "You won." : "It won."));
      } else think();
    });
    return b;
  });
  pad.append(...buttons);
  run.play(run.hud, arena, pad);
}

export const GAME: GameDef = {
  id: "rps", title: "ROCK PAPER SCISSORS", goal: "Outlast it.", group: "games", order: 10,
  tweak: (p) => { p.rounds_to_win += 2; }, start,
};
