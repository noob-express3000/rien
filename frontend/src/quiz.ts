// QUIZ: STUDY (the techniques and where they come from), CARDS (name it, then say whether it is fair), and CHAT (RIEN writes
// a message with a secret tactic and you name it). Text only, never innerHTML.
import { api, saved, type QuizContent } from "./api";
import { el } from "./dom";
import { errorText, ENDED, shell } from "./frame";
import { sound } from "./sound";
import { TACTIC_NAMES, tacticName } from "./tactics";

let content: QuizContent | null = null;
async function load(): Promise<QuizContent> { return (content ??= await api.quiz()); }

const shuffled = <T,>(xs: T[]): T[] => xs.map((x) => [Math.random(), x] as const).sort((a, b) => a[0] - b[0]).map((p) => p[1]);

function chips(options: string[], onPick: (k: string) => void): HTMLElement {
  const row = el("div", { class: "spotform quizopts answers", role: "group" });
  options.forEach((k) => {
    const b = el("button", { class: "chip answer", type: "button" }, tacticName(k));
    b.addEventListener("click", () => { row.querySelectorAll("button").forEach((x) => { (x as HTMLButtonElement).disabled = true; }); b.classList.add("on"); onPick(k); });
    row.append(b);
  });
  return row;
}

export async function quizView(mode: "study" | "cards" | "chat"): Promise<void> {
  shell(el("p", { class: "status" }, "Loading…"));
  try {
    const data = await load();
    if (mode === "study") return study(data);
    if (mode === "cards") return cards(data);
    return liveRound();
  } catch (e) { shell(el("p", { class: "error", role: "alert" }, errorText(e))); }
}

function study(data: QuizContent): void {
  // a contents list: one line per technique, tap to open; the sources are there, but folded away
  shell(el("h2", {}, "Study"), el("p", { class: "k" }, "Each has an honest use and a manipulative one. Tap to open."),
    el("div", { class: "study" }, ...Object.entries(data.tactics).map(([k, t]) =>
      el("details", { class: "fold" }, el("summary", {}, el("h2", {}, tacticName(k))),
        el("div", { class: "fold-body" }, el("p", {}, t.explanation),
          t.sources.length ? el("details", { class: "sources" }, el("summary", {}, "Sources"),
            el("ul", {}, ...t.sources.map((s) => el("li", {}, `${s.title}: ${s.source}`)))) : null)))));
}

function cards(data: QuizContent): void {
  const deck = shuffled(data.cards).slice(0, 12);
  const keys = Object.keys(TACTIC_NAMES).filter((k) => k !== "SAFE_FALLBACK");
  const results: { card_id: string; guess: string | null; fair_guess: boolean | null }[] = [];
  let i = 0;
  const next = () => {
    if (i >= deck.length) return summary();
    const card = deck[i++];
    const body = el("div", { class: "claim" });
    const options = shuffled([card.tactic, ...shuffled(keys.filter((k) => k !== card.tactic)).slice(0, 3)]);
    const fairRow = el("div", { class: "spotform answers fair" });
    const verdict = el("div", {});
    let guess: string | null = null;
    const finish = (fair: boolean) => {
      results.push({ card_id: card.id, guess, fair_guess: fair });
      const ok = guess === card.tactic;
      sound.reply();
      verdict.append(el("p", { class: ok && fair === card.fair ? "mine" : "error" },
        `${ok ? "Right" : `It was ${tacticName(card.tactic)}`}. ${fair === card.fair ? "And yes, " : "But actually, "}this was ${card.fair ? "fair persuasion" : "manipulation"}: ${card.why}`),
      el("button", { class: "primary", type: "button", onclick: next }, i >= deck.length ? "See results" : "Next"));
    };
    const dots = el("div", { class: "trail-meter cards-meter", "aria-hidden": "true" },
      ...deck.map((_, n) => el("i", { class: n < i - 1 ? "on" : "" })));
    body.append(dots, el("p", { class: "k" }, `Card ${i} of ${deck.length}. What is being done?`), el("blockquote", {}, card.text),
      chips(options, (k) => {
        guess = k;
        fairRow.append(el("span", { class: "ask" }, "Fair or foul?"));
        [["fair persuasion", true], ["manipulation", false]].forEach(([label, v]) => {
          const b = el("button", { class: "chip answer", type: "button" }, label as string);
          b.addEventListener("click", () => { fairRow.querySelectorAll("button").forEach((x) => { (x as HTMLButtonElement).disabled = true; }); finish(v as boolean); });
          fairRow.append(b);
        });
      }), fairRow, verdict);
    shell(el("h2", {}, "Cards"), body);
  };
  const summary = () => {
    const right = results.filter((r, n) => r.guess === deck[n].tactic).length;
    const fairRight = results.filter((r, n) => r.fair_guess === deck[n].fair).length;
    const missed = [...new Set(results.map((r, n) => (r.guess === deck[n].tactic ? null : deck[n].tactic)).filter(Boolean))] as string[];
    const s = saved.get();
    if (s) void api.quizCards(s, results).catch(() => undefined);
    shell(el("h2", {}, "Cards: done"), el("p", {}, `Named the tactic: ${right} of ${deck.length}. Fair or foul: ${fairRight} of ${deck.length}.`),
      missed.length ? el("div", { class: "claim" }, el("p", { class: "k" }, "Blind spots"), ...missed.map((k) =>
        el("p", {}, `${tacticName(k)}: ${data.tactics[k]?.explanation ?? ""}`))) : el("p", {}, "No blind spots this round."),
      el("button", { class: "primary", type: "button", onclick: () => cards(data) }, "Again"));
  };
  next();
}

async function liveRound(): Promise<void> {
  const s = saved.get();
  const known = s ? await api.session(s).catch(() => null) : null;
  if (!s || !known || ENDED.includes(known.status)) {
    shell(el("h2", {}, "Chat quiz"), el("p", {}, "This one needs a live chat. Start one first, then come back."));
    return;
  }
  shell(el("p", { class: "status" }, "RIEN is writing one…"));
  try {
    const r = await api.quizRound(s);
    const out = el("div", {});
    shell(el("h2", {}, "Chat quiz"), el("p", { class: "k" }, "RIEN wrote this using one technique. Which?"),
      el("div", { class: "bubble ai" }, el("span", { class: "who" }, "Rien"), el("p", {}, r.text)),
      chips(r.options, async (k) => {
        try {
          const a = await api.quizAnswer(s, r.round_id, k);
          sound.reply();
          out.append(el("p", { class: a.correct ? "mine" : "error" }, a.correct ? "Caught." : `Not quite: it was ${tacticName(a.answer)}.`),
            el("p", { class: "k" }, a.explanation), el("button", { class: "primary", type: "button", onclick: () => void liveRound() }, "Another"));
        } catch (e) { out.append(el("p", { class: "error" }, errorText(e))); }
      }), out);
  } catch (e) { shell(el("p", { class: "error", role: "alert" }, errorText(e))); }
}
