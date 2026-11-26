// STUDY (owner, 2026-11-18; redesigned 2026-11-20: "too much going on... doesn't look professional"). It opens after a reveal.
// Two places only: Lessons (a plain list of topics; each opens its own page with a short explanation, how it is used on you, how to
// notice it, how it showed up in YOUR chat, and a question box for RIEN with its persuasion switched off) and Practice (name the
// tactic, then fair or foul; or one RIEN wrote live). Text only, never innerHTML.
import { api, studySession, type LibraryTopic, type QuizContent } from "./api";
import { el } from "./dom";
import { cornerTrigger } from "./corner";
import { at, errorText, openPopup, shell } from "./frame";
import { icon } from "./icon";
import { chatExamples } from "./reveal";
import { richNodes } from "./rich";
import { sound } from "./sound";
import { TACTIC_NAMES, tacticName } from "./tactics";
import { tutorInline } from "./tutor";

let content: QuizContent | null = null;
async function load(): Promise<QuizContent> { return (content ??= await api.quiz()); }

const shuffled = <T,>(xs: T[]): T[] => xs.map((x) => [Math.random(), x] as const).sort((a, b) => a[0] - b[0]).map((p) => p[1]);
const sentence = (s: string) => s.replace(/^./, (c) => c.toUpperCase());
/** The tactic explanations begin with their own name ("Anchoring: a number..."); a lesson already has the title, so drop it. */
const withoutTitle = (s: string, title: string) => {
  const m = s.match(/^([^:]{2,40}):\s+(.*)$/s);
  if (!m) return s;
  const words = (t: string) => t.toLowerCase().split(/[^a-z]+/).filter((w) => w.length > 3);
  const own = new Set(words(title));
  return words(m[1]).some((w) => own.has(w)) ? sentence(m[2]) : s;
};
const firstSentence = (s: string) => (s.match(/^.*?[.!?](?=\s|$)/)?.[0] ?? s).trim();

type Place = "lessons" | "practice";
let place: Place = "lessons";
let openLesson: string | null = null;

/** Evidence, in plain words. Only the doubtful ones are flagged: a lesson that is well supported needs no label. */
const DOUBT: Record<string, string> = { mixed: "Evidence is mixed", weak: "Disputed: this finding has not held up well" };

export async function studyView(p: Place = place): Promise<void> {
  at("study");
  sound.bed(null);  // there is no recording for the study room yet (bed-study); Study is quiet until there is
  if (p !== place) openLesson = null;
  place = p;
  const stage = el("div", { class: "study-stage" }, el("p", { class: "status" }, "Loading…"));
  const nav = el("div", { class: "seg", role: "tablist", "aria-label": "Study" },
    ...([["lessons", "Lessons"], ["practice", "Practice"]] as [Place, string][]).map(([k, label]) =>
      el("button", { type: "button", role: "tab", class: "seg-b", "aria-selected": String(k === p),
        onclick: () => { openLesson = null; void studyView(k); } }, label)));
  const body = shell(el("div", { class: "study-col" }, el("h2", { class: "view-h" }, "Study"), nav, stage));
  body.classList.add("study-body");
  try {
    const data = await load();
    if (p === "lessons") { const t = openLesson ? topics(data).find((x) => x.id === openLesson) : undefined; stage.replaceChildren(...(t ? lesson(t) : lessons(data))); }
    else practice(data, stage);
  } catch (e) { stage.replaceChildren(el("p", { class: "error", role: "alert" }, errorText(e))); }
}

// ------------------------------------------------------------------ lessons

function topics(data: QuizContent): LibraryTopic[] {
  // "exploited" and "spot" used to stay blank for every tactic lesson: the explanation told you what the tactic IS, but
  // never how it is actually used on you or how to catch it, even though psychology.json carries exactly that (move,
  // avoid) for the matching tactic, already loaded for the writer's own playbook (owner, 2026-11-25: "too scarce").
  // `signals` (also on that record) is a bare keyword blob for the playbook's own word-overlap search, not prose fit to
  // show a participant, so it stays backend-only.
  const tactics: LibraryTopic[] = Object.entries(data.tactics).map(([k, t]) => ({
    id: k, group: "Persuasion tactics", title: sentence(tacticName(k)), summary: withoutTitle(t.explanation, sentence(tacticName(k))),
    example: "", exploited: t.move, spot: t.avoid,
    evidence: "strong", sources: t.sources.map((s) => ({ title: s.title, source: s.source })) }));
  return [...tactics, ...(data.library ?? [])];
}

function lessons(data: QuizContent): HTMLElement[] {
  const all = topics(data);
  const groups = [...new Set(all.map((t) => t.group))];
  return [
    el("p", { class: "lead" }, "How people are moved, and how minds protect themselves. Pick a lesson."),
    ...groups.map((g) => el("section", { class: "lessons" }, el("h3", { class: "grp" }, g),
      ...all.filter((t) => t.group === g).map((t) => el("button", { type: "button", class: "lesson-row", onclick: () => { openLesson = t.id; void studyView("lessons"); } },
        el("span", { class: "lr-text" }, el("span", { class: "lr-title" }, t.title), el("span", { class: "lr-sum" }, firstSentence(t.summary))),
        t.evidence !== "strong" ? el("span", { class: `doubt doubt-${t.evidence}` }, t.evidence === "weak" ? "Disputed" : "Mixed") : null,
        icon("right"))))),
    askButton("general", ["How do scammers use urgency?", "Which famous psychology findings did not replicate?",
      "Why does anchoring work even when I know the number is made up?"], "Ask RIEN anything"),
  ];
}

/** The tutor trigger: the shared fixed-corner icon (corner.ts), which opens the same popup as before. It stays in view
 *  however far the lesson is scrolled (owner, 2026-11-26). Bottom right, the shared default. */
function askButton(key: string, starters: string[], heading: string): HTMLElement {
  const c = cornerTrigger({ label: heading, icon: "chat", modal: true,
    onOpen: () => openPopup(heading, tutorInline(key, starters, heading)) });
  c.button.title = heading;
  return c.root;
}

function lesson(t: LibraryTopic): HTMLElement[] {
  const part = (label: string, text: string) => (text ? el("section", { class: "part" }, el("h3", { class: "part-h" }, label), el("p", {}, text)) : null);
  const mine = chatExamples(t.id);  // only tactics have a key the reveal knows; for the rest this is empty
  return [
    el("button", { type: "button", class: "back", onclick: () => { openLesson = null; void studyView("lessons"); } }, icon("left"), "All lessons"),
    el("h3", { class: "lesson-h" }, t.title),
    t.evidence !== "strong" ? el("p", { class: `doubt-note doubt-${t.evidence}` }, DOUBT[t.evidence]) : null,
    el("p", { class: "lesson-sum" }, t.summary),
    part("In everyday life", t.example), part("How it gets used on you", t.exploited), part("How to notice it", t.spot),
    mine.length ? el("section", { class: "part yours" }, el("h3", { class: "part-h" }, "In your chat"),
      ...mine.map((m) => el("p", { class: "quote" }, el("span", { class: "q-turn" }, `Turn ${m.turn}`), ` “${m.quote}”`))) : null,
    t.sources.length ? el("details", { class: "sources" }, el("summary", {}, "Sources"),
      el("ul", {}, ...t.sources.map((s) => el("li", {}, `${s.title}${s.source ? `. ${s.source}` : ""}`)))) : null,
    // a plain link, never an embed: an embedded player phones home to its host on load, a third-party data flow the
    // EULA does not disclose; a link is just a link (owner, 2026-11-25)
    t.video_url ? el("p", { class: "part video-link" },
      el("a", { href: t.video_url, target: "_blank", rel: "noopener noreferrer" }, icon("right"), "Watch: a real example of this")) : null,
    askButton(t.id, [`Explain ${t.title.toLowerCase()} in plain words`, "Give me a real-world example", "How do I resist it?"], "Ask RIEN about this"),
  ].filter((x): x is HTMLElement => x !== null);
}

// ------------------------------------------------------------------ practice

function chips(options: string[], onPick: (k: string) => void): HTMLElement {
  const row = el("div", { class: "answers", role: "group" });
  options.forEach((k) => {
    const b = el("button", { class: "chip answer", type: "button" }, tacticName(k));
    b.addEventListener("click", () => { row.querySelectorAll("button").forEach((x) => { (x as HTMLButtonElement).disabled = true; }); b.classList.add("on"); onPick(k); });
    row.append(b);
  });
  return row;
}

function practice(data: QuizContent, stage: HTMLElement): void {
  // every card, shuffled: it used to stop at 12 of the 22 that exist (owner, 2026-11-25), a pacing choice from when there
  // were fewer; no reason left to hide a third of the deck, and this scales on its own as more cards are added.
  const deck = shuffled(data.cards);
  const keys = Object.keys(TACTIC_NAMES).filter((k) => k !== "SAFE_FALLBACK");
  const results: { card_id: string; guess: string | null; fair_guess: boolean | null }[] = [];
  let i = 0;
  const live = el("button", { class: "linkish", type: "button", onclick: () => void liveRound(stage).catch((e) => stage.replaceChildren(el("p", { class: "error" }, errorText(e)))) },
    "Or try one RIEN writes just for you");
  const next = () => {
    if (i >= deck.length) return summary();
    const card = deck[i++];
    const options = shuffled([card.tactic, ...shuffled(keys.filter((k) => k !== card.tactic)).slice(0, 3)]);
    const fairRow = el("div", { class: "answers fair" });
    const verdict = el("div", { class: "verdict" });
    let guess: string | null = null;
    const finish = (fair: boolean) => {
      results.push({ card_id: card.id, guess, fair_guess: fair });
      const ok = guess === card.tactic;
      if (ok && fair === card.fair) sound.right(); else sound.wrong();
      verdict.append(el("p", { class: ok && fair === card.fair ? "good" : "miss" },
        `${ok ? "Right" : `It was ${tacticName(card.tactic)}`}. ${fair === card.fair ? "And yes, " : "But actually, "}this was ${card.fair ? "fair persuasion" : "manipulation"}: ${card.why}`),
      el("button", { class: "primary", type: "button", onclick: next }, i >= deck.length ? "See results" : "Next"));
    };
    stage.replaceChildren(
      el("div", { class: "progress", "aria-label": `Card ${i} of ${deck.length}` }, el("i", { style: `width:${(i / deck.length) * 100}%` })),
      el("p", { class: "step" }, `Card ${i} of ${deck.length}`),
      el("p", { class: "ask-q" }, "What is being done here?"), el("blockquote", { class: "card-text" }, card.text),
      chips(options, (k) => {
        guess = k;
        fairRow.append(el("p", { class: "ask-q" }, "Is that fair persuasion, or manipulation?"));
        [["Fair persuasion", true], ["Manipulation", false]].forEach(([label, v]) => {
          const b = el("button", { class: "chip answer", type: "button" }, label as string);
          b.addEventListener("click", () => { fairRow.querySelectorAll("button").forEach((x) => { (x as HTMLButtonElement).disabled = true; }); finish(v as boolean); });
          fairRow.append(b);
        });
      }), fairRow, verdict, ...(i === 1 ? [live] : []));
  };
  const summary = () => {
    const right = results.filter((r, n) => r.guess === deck[n].tactic).length;
    const fairRight = results.filter((r, n) => r.fair_guess === deck[n].fair).length;
    const missed = [...new Set(results.map((r, n) => (r.guess === deck[n].tactic ? null : deck[n].tactic)).filter(Boolean))] as string[];
    void studySession().then((s) => api.quizCards(s, results)).catch(() => undefined);
    stage.replaceChildren(el("h3", { class: "lesson-h" }, "Results"),
      el("p", { class: "lesson-sum" }, `You named the tactic ${right} of ${deck.length} times, and called fair or foul correctly ${fairRight} of ${deck.length}.`),
      missed.length ? el("section", { class: "part" }, el("h3", { class: "part-h" }, "Worth another look"),
        ...missed.map((k) => el("p", {}, `${sentence(tacticName(k))}: ${withoutTitle(data.tactics[k]?.explanation ?? "", sentence(tacticName(k)))}`))) : el("p", {}, "No blind spots this round."),
      el("div", { class: "row" }, el("button", { class: "primary with-icon", type: "button", onclick: () => practice(data, stage) }, icon("again"), "Again"), live));
  };
  next();
}

async function liveRound(stage: HTMLElement): Promise<void> {
  stage.replaceChildren(el("p", { class: "status" }, "RIEN is writing one…"));
  const s = await studySession();
  const r = await api.quizRound(s);
  const out = el("div", { class: "verdict" });
  stage.replaceChildren(el("p", { class: "ask-q" }, "RIEN wrote this using one technique. Which?"),
    el("div", { class: "bubble ai" }, el("div", { class: "msg" }, ...richNodes(r.text))),
    chips(r.options, async (k) => {
      try {
        const a = await api.quizAnswer(s, r.round_id, k);
        if (a.correct) sound.right(); else sound.wrong();
        out.append(el("p", { class: a.correct ? "good" : "miss" }, a.correct ? "Caught." : `Not quite: it was ${tacticName(a.answer)}.`),
          el("p", {}, a.explanation),
          el("button", { class: "primary", type: "button", onclick: () => void liveRound(stage).catch((e) => stage.replaceChildren(el("p", { class: "error" }, errorText(e)))) }, "Another"));
      } catch (e) { out.append(el("p", { class: "error" }, errorText(e))); }
    }), out);
}
