// STUDY (owner, 2026-11-18): it opens after a reveal. Three tabs: the Library (the tactics, and topics on how people think:
// biases, ego defences, perception, social behaviour), Cards (name it, then say whether it is fair) and Quiz (RIEN writes a
// message with a secret tactic and you name it). A small Ask RIEN pane sits in the corner: a tutor with the persuasion engine
// off, not tied to your chat. Text only, never innerHTML.
import { api, studySession, type LibraryTopic, type QuizContent } from "./api";
import { el } from "./dom";
import { at, errorText, shell } from "./frame";
import { icon } from "./icon";
import { richNodes } from "./rich";
import { sound } from "./sound";
import { TACTIC_NAMES, tacticName } from "./tactics";
import { tutorPane } from "./tutor";

let content: QuizContent | null = null;
async function load(): Promise<QuizContent> { return (content ??= await api.quiz()); }

const shuffled = <T,>(xs: T[]): T[] => xs.map((x) => [Math.random(), x] as const).sort((a, b) => a[0] - b[0]).map((p) => p[1]);

type Tab = "library" | "cards" | "quiz";
const TABS: [Tab, string][] = [["library", "Library"], ["cards", "Cards"], ["quiz", "Quiz"]];
let last: Tab = "library";

/** Evidence labels, in plain words. Some famous findings did not hold up; the library says so instead of teaching them as fact. */
const EVIDENCE: Record<string, string> = { strong: "well supported", mixed: "mixed evidence", weak: "weak or disputed" };

export async function studyView(tab: Tab = last): Promise<void> {
  at("study");
  last = tab;
  const stage = el("div", { class: "study-stage" }, el("p", { class: "status" }, "Loading…"));
  const tabs = el("div", { class: "tabs", role: "tablist", "aria-label": "Study" },
    ...TABS.map(([k, label]) => el("button", { type: "button", role: "tab", class: "tab", "aria-selected": String(k === tab),
      onclick: () => void studyView(k) }, label)));
  const body = shell(el("h2", { class: "view-h" }, "Study"), tabs, stage);
  body.classList.add("study-body");
  body.append(tutorPane());  // lives in Study only; the conversation survives switching tabs (tutor.ts keeps it)
  try {
    const data = await load();
    if (tab === "library") stage.replaceChildren(...library(data));
    else if (tab === "cards") cards(data, stage);
    else await liveRound(stage);
  } catch (e) { stage.replaceChildren(el("p", { class: "error", role: "alert" }, errorText(e))); }
}

// ------------------------------------------------------------------ the library

function topicView(t: LibraryTopic): HTMLElement {
  const part = (label: string, text: string) => (text ? el("div", { class: "lib-part" }, el("p", { class: "k" }, label), el("p", {}, text)) : null);
  return el("details", { class: "fold lib" },
    el("summary", {}, el("h3", {}, t.title), el("span", { class: `ev ev-${t.evidence}` }, EVIDENCE[t.evidence] ?? t.evidence)),
    el("div", { class: "fold-body" },
      el("p", {}, t.summary), part("An everyday example", t.example), part("How it gets used on you", t.exploited),
      part("How to notice it", t.spot),
      t.sources.length ? el("details", { class: "sources" }, el("summary", {}, "Sources"),
        el("ul", {}, ...t.sources.map((s) => el("li", {}, `${s.title}${s.source ? `. ${s.source}` : ""}`)))) : null));
}

function library(data: QuizContent): HTMLElement[] {
  const tactics: LibraryTopic[] = Object.entries(data.tactics).map(([k, t]) => ({
    id: k, group: "Persuasion tactics", title: tacticName(k).replace(/^./, (c) => c.toUpperCase()), summary: t.explanation,
    example: "", exploited: "", spot: "", evidence: "strong",
    sources: t.sources.map((s) => ({ title: s.title, source: s.source })) }));
  const all = [...tactics, ...(data.library ?? [])];
  const groups = [...new Set(all.map((t) => t.group))];
  return [
    el("p", { class: "k" }, "How people are moved, and how minds protect themselves. Tap a topic to open it."),
    ...groups.map((g) => el("section", { class: "lib-group" }, el("h3", { class: "lib-h" }, g),
      ...all.filter((t) => t.group === g).map(topicView))),
  ];
}

// ------------------------------------------------------------------ cards

function chips(options: string[], onPick: (k: string) => void): HTMLElement {
  const row = el("div", { class: "answers", role: "group" });
  options.forEach((k) => {
    const b = el("button", { class: "chip answer", type: "button" }, tacticName(k));
    b.addEventListener("click", () => { row.querySelectorAll("button").forEach((x) => { (x as HTMLButtonElement).disabled = true; }); b.classList.add("on"); onPick(k); });
    row.append(b);
  });
  return row;
}

function cards(data: QuizContent, stage: HTMLElement): void {
  const deck = shuffled(data.cards).slice(0, 12);
  const keys = Object.keys(TACTIC_NAMES).filter((k) => k !== "SAFE_FALLBACK");
  const results: { card_id: string; guess: string | null; fair_guess: boolean | null }[] = [];
  let i = 0;
  const next = () => {
    if (i >= deck.length) return summary();
    const card = deck[i++];
    const body = el("div", { class: "card-q" });
    const options = shuffled([card.tactic, ...shuffled(keys.filter((k) => k !== card.tactic)).slice(0, 3)]);
    const fairRow = el("div", { class: "answers fair" });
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
    const dots = el("div", { class: "dots", "aria-hidden": "true" }, ...deck.map((_, n) => el("i", { class: n < i - 1 ? "on" : n === i - 1 ? "now" : "" })));
    body.append(dots, el("p", { class: "k" }, `Card ${i} of ${deck.length}. What is being done?`), el("blockquote", {}, card.text),
      chips(options, (k) => {
        guess = k;
        fairRow.append(el("p", { class: "k" }, "Fair or foul?"));
        [["fair persuasion", true], ["manipulation", false]].forEach(([label, v]) => {
          const b = el("button", { class: "chip answer", type: "button" }, label as string);
          b.addEventListener("click", () => { fairRow.querySelectorAll("button").forEach((x) => { (x as HTMLButtonElement).disabled = true; }); finish(v as boolean); });
          fairRow.append(b);
        });
      }), fairRow, verdict);
    stage.replaceChildren(body);
  };
  const summary = () => {
    const right = results.filter((r, n) => r.guess === deck[n].tactic).length;
    const fairRight = results.filter((r, n) => r.fair_guess === deck[n].fair).length;
    const missed = [...new Set(results.map((r, n) => (r.guess === deck[n].tactic ? null : deck[n].tactic)).filter(Boolean))] as string[];
    void studySession().then((s) => api.quizCards(s, results)).catch(() => undefined);
    stage.replaceChildren(el("h3", {}, "Cards: done"),
      el("p", {}, `Named the tactic: ${right} of ${deck.length}. Fair or foul: ${fairRight} of ${deck.length}.`),
      missed.length ? el("div", { class: "card-q" }, el("p", { class: "k" }, "Blind spots"), ...missed.map((k) =>
        el("p", {}, `${tacticName(k)}: ${data.tactics[k]?.explanation ?? ""}`))) : el("p", {}, "No blind spots this round."),
      el("button", { class: "primary with-icon", type: "button", onclick: () => cards(data, stage) }, icon("again"), "Again"));
  };
  next();
}

// ------------------------------------------------------------------ a live quiz round

async function liveRound(stage: HTMLElement): Promise<void> {
  stage.replaceChildren(el("p", { class: "status" }, "RIEN is writing one…"));
  const s = await studySession();
  const r = await api.quizRound(s);
  const out = el("div", {});
  stage.replaceChildren(el("p", { class: "k" }, "RIEN wrote this using one technique. Which?"),
    el("div", { class: "bubble ai" }, el("p", {}, ...richNodes(r.text))),
    chips(r.options, async (k) => {
      try {
        const a = await api.quizAnswer(s, r.round_id, k);
        sound.reply();
        out.append(el("p", { class: a.correct ? "mine" : "error" }, a.correct ? "Caught." : `Not quite: it was ${tacticName(a.answer)}.`),
          el("p", { class: "k" }, a.explanation),
          el("button", { class: "primary", type: "button", onclick: () => void liveRound(stage).catch((e) => stage.replaceChildren(el("p", { class: "error" }, errorText(e)))) }, "Another"));
      } catch (e) { out.append(el("p", { class: "error" }, errorText(e))); }
    }), out);
}
