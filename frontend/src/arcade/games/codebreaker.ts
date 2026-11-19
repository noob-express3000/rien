// Evil code-breaker (Mastermind). Rien may switch its secret code to any code that fits every clue it has already shown, picking
// the one that tells you least about your latest guess (rules and proof in ../logic/codebreaker.ts). Each colour also has a
// letter and a shape, so the game does not depend on telling colours apart.
import { el } from "../../dom";
import { sound } from "../../sound";
import { GUESS_LIMIT, PEGS, guessOnce, isWin, randomCode, type Code, type Feedback, type Turn } from "../logic/codebreaker.ts";
import type { GameDef, Run } from "../kit";
import "./codebreaker.css";

/** Six pegs: a colour, a letter and a shape (the shape is a CSS class in codebreaker.css). */
const PALETTE = [
  { letter: "R", name: "red circle", cls: "c0" },
  { letter: "B", name: "blue square", cls: "c1" },
  { letter: "Y", name: "yellow triangle", cls: "c2" },
  { letter: "G", name: "green diamond", cls: "c3" },
  { letter: "P", name: "pink hexagon", cls: "c4" },
  { letter: "O", name: "orange cross", cls: "c5" },
] as const;

const peg = (c: number | null): HTMLElement =>
  c === null ? el("span", { class: "cb-peg empty" })
    : el("span", { class: `cb-peg ${PALETTE[c].cls}`, "aria-label": PALETTE[c].name }, el("b", {}, PALETTE[c].letter));

/** Small answer pegs: a solid one per exact, a ring per right-colour-wrong-place. */
function answer(fb: Feedback | null): HTMLElement {
  const dots: HTMLElement[] = [];
  for (let i = 0; i < PEGS; i++) dots.push(el("i", { class: !fb ? "" : i < fb.exact ? "exact" : i < fb.exact + fb.colour ? "colour" : "" }));
  return el("span", { class: "cb-fb", "aria-label": fb ? `${fb.exact} exact, ${fb.colour} right colour in the wrong place` : "no answer yet" }, ...dots);
}

function start(run: Run): void {
  const secret = { code: randomCode() };
  const turns: Turn[] = [];
  let row: number[] = [], done = false;
  const left = el("span", { class: "pill" });
  const hud = el("div", { class: "hud" }, left);
  const status = el("p", { class: "versus", "aria-live": "polite" }, "Four pegs. Colours may repeat.");

  const board = el("div", { class: "cb-board" });
  const limit = run.rule.limit ?? GUESS_LIMIT;
  run.lead = () => (turns.length ? turns[turns.length - 1].fb.exact - 1 : 0);  // pegs in place beyond the first: it cheats harder
  const rows = Array.from({ length: limit }, () => {
    const pegs = el("span", { class: "cb-pegs" }), fb = el("span", { class: "cb-fbslot" }, answer(null));
    const r = el("div", { class: "cb-row" }, pegs, fb);
    board.append(r);
    return { r, pegs, fb };
  });
  const drawRow = (i: number, code: readonly number[]) =>
    rows[i].pegs.replaceChildren(...Array.from({ length: PEGS }, (_, k) => peg(k < code.length ? code[k] : null)));
  const legend = el("p", { class: "cb-legend" }, el("span", { class: "cb-fb" }, el("i", { class: "exact" })), " right place  ",
    el("span", { class: "cb-fb" }, el("i", { class: "colour" })), " right colour");

  const send = el("button", { class: "primary", type: "button", disabled: true }, "GUESS");
  const undo = el("button", { class: "ghost", type: "button", "aria-label": "Remove last peg" }, "UNDO");
  const keys = PALETTE.map((p, c) => {
    const b = el("button", { class: "cb-key", type: "button", "aria-label": p.name }, peg(c));
    b.addEventListener("click", () => add(c));
    return b;
  });
  const pad = el("div", { class: "cb-pad" }, el("div", { class: "cb-keys" }, ...keys), el("div", { class: "cb-act" }, undo, send));

  const turn = () => turns.length;
  const refresh = () => {
    if (done) return;
    drawRow(turn(), row);
    send.disabled = row.length < PEGS;
    left.textContent = `GUESSES ${limit - turn()}`;
    rows.forEach((r, i) => r.r.classList.toggle("now", i === turn()));
  };
  function add(c: number): void { if (done || row.length >= PEGS) return; sound.click(); row.push(c); refresh(); }
  undo.addEventListener("click", () => { if (done) return; row.pop(); refresh(); });
  send.addEventListener("click", () => {
    if (done || row.length < PEGS) return;
    sound.click();
    const i = turn(), guess: Code = [...row];
    const { fb } = guessOnce(turns, secret, guess, () => run.cheats());
    drawRow(i, guess);
    rows[i].fb.replaceChildren(answer(fb));
    row = [];
    if (isWin(fb)) finish(true);
    else if (turns.length >= limit) finish(false);
    else { status.textContent = `${fb.exact} in place, ${fb.colour} misplaced.`; refresh(); }
  });

  function finish(w: boolean): void {
    done = true;
    rows.forEach((r) => r.r.classList.remove("now"));
    left.textContent = `GUESSES ${limit - turns.length}`;
    status.replaceChildren(document.createTextNode(w ? "Cracked." : "The code was "), ...(w ? [] : secret.code.map(peg)));
    pad.replaceWith(el("div", { class: "cb-slot" }));
    run.round(w);
    run.end(w, w ? "Code cracked. You win." : "Out of guesses. It wins.");
  }

  refresh();
  run.play(hud, el("div", { class: "cb-stage" }, board, legend, status), pad);
}

export const GAME: GameDef = {
  id: "codebreaker", title: "CODE-BREAKER", goal: "Crack the 4-peg code. It may change it.", order: 60, start,
  ruleText: (r) => `${r.limit ?? GUESS_LIMIT} guesses.`,
};
