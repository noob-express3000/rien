// Evil hangman. Rien commits to a word LENGTH; when it cheats it may switch to another word that still fits every letter and gap
// shown, choosing the largest family of words (rules and proof in ../logic/hangman.ts). Lives are a cold bar that thaws away.
import { el } from "../../dom";
import { sound } from "../../sound";
import { LIVES, guess, newGame, patternOf } from "../logic/hangman.ts";
import { WORDS } from "../logic/words.ts";
import type { GameDef, Run } from "../kit";
import "./hangman.css";

const ROWS = ["ABCDEFG", "HIJKLMN", "OPQRSTU", "VWXYZ"];  // seven to a row: keys stay wide enough to tap

function start(run: Run): void {
  const lives = run.rule.limit ?? LIVES;
  const g = newGame(Math.random, WORDS, lives);
  let hits = 0, misses = 0;
  run.lead = () => hits - misses;  // right letters ahead of wrong ones: it cheats harder
  let done = false;
  const left = el("span", { class: "pill" });
  const meter = el("span", { class: "hm-meter", role: "img" },
    ...Array.from({ length: lives }, () => el("i")));
  const hud = el("div", { class: "hud" }, left, meter);
  const slots = Array.from({ length: g.length }, () => el("span", { class: "hm-slot" }));
  const word = el("div", { class: "hm-word", role: "text" }, ...slots);
  const wrong = el("p", { class: "hm-wrong", "aria-live": "polite" }, "No wrong letters yet.");
  const keys = new Map<string, HTMLButtonElement>();

  const draw = () => {
    const pattern = patternOf(g.word, g.guessed);
    slots.forEach((s, i) => { s.textContent = pattern[i] === "_" ? "" : pattern[i].toUpperCase(); s.classList.toggle("on", pattern[i] !== "_"); });
    word.setAttribute("aria-label", `${g.length} letters: ${[...pattern].map((c) => (c === "_" ? "blank" : c)).join(" ")}`);
    const bad = g.guessed.filter((c) => !g.word.includes(c));
    wrong.textContent = bad.length ? `Wrong: ${bad.join(" ").toUpperCase()}` : "No wrong letters yet.";
    left.textContent = `LIVES ${g.lives}`;
    meter.setAttribute("aria-label", `${g.lives} of ${lives} lives left`);
    [...meter.children].forEach((c, i) => c.classList.toggle("gone", i >= g.lives));
  };

  function pick(letter: string): void {
    if (done || g.guessed.includes(letter)) return;
    sound.click();
    const r = guess(g, letter, () => run.cheats());
    if (!r.repeat) { if (r.hit) hits += 1; else misses += 1; }
    const k = keys.get(letter)!;
    k.disabled = true;
    k.classList.add(r.hit ? "right" : "wrong");
    draw();
    if (r.won || r.lost) finish(r.won);
  }

  function finish(w: boolean): void {
    done = true;
    keys.forEach((k) => { k.disabled = true; });
    if (!w) slots.forEach((s, i) => { s.textContent = g.word[i].toUpperCase(); s.classList.add("on", "shown"); });  // the word it ended on
    run.round(w);
    run.end(w, w ? "Word found. You win." : "Frozen out. It wins.");
  }

  const pad = el("div", { class: "hm-keys" }, ...ROWS.map((row) => el("div", { class: "hm-krow" }, ...[...row].map((ch) => {
    const k = el("button", { class: "hm-key", type: "button", "aria-label": ch }, ch);
    k.addEventListener("click", () => pick(ch.toLowerCase()));
    keys.set(ch.toLowerCase(), k);
    return k;
  }))));

  draw();
  run.play(hud, el("div", { class: "hm-stage" }, word, wrong), pad);
}

export const GAME: GameDef = {
  id: "hangman", title: "HANGMAN", goal: "Find the word before the cold gets you. The word may change.", order: 70, start,
  ruleText: (r) => `${r.limit ?? LIVES} lives.`,
};
