// Rien says: Simon says with tricky wording. Obey only instructions that begin with exactly "RIEN SAYS"; do nothing for the rest
// (doing nothing is correct, and the timer just runs out). The rules and the wordings are in ../logic/riensays.ts.
import { el } from "../../dom";
import { sound } from "../../sound";
import { judge, LIMIT, LIVES, next, pad, PADS, score, start as newGame, TARGET, type Game, type Instruction, type Response } from "../logic/riensays.ts";
import type { GameDef, Run } from "../kit";
import "./riensays.css";

const NS = "http://www.w3.org/2000/svg";
/** A pad's shape, drawn (the font has no shape glyphs). */
function shape(kind: (typeof PADS)[number]["shape"]): SVGElement {
  const s = document.createElementNS(NS, "svg");
  s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true");
  const n = document.createElementNS(NS, kind === "circle" ? "circle" : kind === "square" ? "rect" : "polygon");
  const attrs: Record<string, string> = kind === "circle" ? { cx: "12", cy: "12", r: "9" }
    : kind === "square" ? { x: "4", y: "4", width: "16", height: "16" }
      : kind === "triangle" ? { points: "12,3 22,21 2,21" } : { points: "12,2 22,12 12,22 2,12" };
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  n.setAttribute("fill", "currentColor");
  s.append(n);
  return s;
}

function start(run: Run): void {
  let g: Game = newGame();
  let cur: Instruction | null = null;
  let open = false;     // an instruction is waiting for an answer
  let timeout = 0, tick = 0, shownAt = 0;

  const target = run.rule.need ?? TARGET;
  run.lead = () => Math.floor(g.right / 4) - g.mistakes;  // a point per four right, less a point per mistake
  const right = el("span", { class: "pill you" }, `RIGHT 0/${target}`);
  const lives = el("span", { class: "pips", "aria-label": `${LIVES} lives` });
  const livesPill = el("span", { class: "pill rien" }, "LIVES", lives);
  const drawLives = () => lives.replaceChildren(...Array.from({ length: LIVES }, (_, i) => el("i", { class: i < g.lives ? "on" : "" })));
  drawLives();
  const hud = el("div", { class: "hud" }, right, livesPill);

  const said = el("p", { class: "rs-said", "aria-live": "assertive" }, "");
  const word = el("p", { class: "rs-word", "aria-hidden": "true" }, "");
  const bar = el("div", { class: "rs-fill" });
  const feedback = el("p", { class: "rs-feedback", "aria-live": "polite" }, "Obey only RIEN SAYS.");
  const stage = el("div", { class: "rs" }, said, word, el("div", { class: "rs-bar", "aria-hidden": "true" }, bar), feedback);

  const grid = el("div", { class: "rs-pads" }, ...PADS.map((p) => {
    const b = el("button", { class: "rs-pad", type: "button", "aria-label": `${p.word} ${p.shape}`, onclick: () => answer(p.id) },
      shape(p.shape), el("span", {}, p.letter));
    b.style.background = p.hex;
    return b;
  }));

  function say(i: Instruction): void {
    said.textContent = i.text;
    if (i.word) { word.textContent = pad(i.word.id).word; word.style.color = pad(i.word.ink).hex; } else word.textContent = "";
  }

  function ask(): void {
    if (!stage.isConnected || g.done) return;
    // The director's cheat picks the nasty wordings. It never softens.
    cur = next(Math.random, run.cheats());
    say(cur);
    feedback.textContent = "";
    open = true;
    shownAt = Date.now();
    bar.style.width = "100%";
    window.clearInterval(tick);
    tick = window.setInterval(() => {
      if (!stage.isConnected) { window.clearInterval(tick); window.clearTimeout(timeout); return; }
      bar.style.width = `${Math.max(0, 100 - ((Date.now() - shownAt) / (cur?.limit ?? LIMIT.mild)) * 100)}%`;
    }, 100);
    window.clearTimeout(timeout);
    timeout = window.setTimeout(() => answer("none"), cur.limit);
  }

  function answer(r: Response): void {
    if (!open || !cur) return;
    open = false;
    window.clearTimeout(timeout);
    window.clearInterval(tick);
    if (r !== "none") sound.click();
    const ok = judge(cur, r);
    g = score(g, ok, target);
    right.textContent = `RIGHT ${g.right}/${target}`;
    drawLives();
    if (ok) feedback.textContent = cur.obey ? "Right." : "Right. You ignored it.";
    else feedback.textContent = cur.expect === null ? (cur.obey ? "RIEN SAYS don't tap. You tapped." : "That was not RIEN SAYS.")
      : r === "none" ? "Too slow. That was RIEN SAYS." : "Wrong pad.";
    if (g.done) {
      run.round(g.won);
      run.end(g.won, g.won ? `${target} right.` : "Out of lives.");
      return;
    }
    window.setTimeout(ask, 1000);
  }

  run.play(hud, stage, grid);
  window.setTimeout(ask, 600);
}

export const GAME: GameDef = {
  id: "riensays", title: "RIEN SAYS", goal: "Obey only exact RIEN SAYS. Ignore everything else.", order: 140, start,
  ruleText: (r) => `${r.need ?? TARGET} right, ${LIVES} lives.`,
};
