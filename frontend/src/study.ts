// STUDY (owner, 2026-11-18; redesigned 2026-11-20, 2026-11-26 and 2026-12-01). It opens after a reveal. No page header: the
// two places (Lessons, Quiz) sit in the top bar. Lessons: a plain list of topics, each with its own page; the tutor in the
// corner is the deeper-explanation mechanism. Quiz: name the tactic and flip the switch if it was manipulation, 10 seconds a
// question, on a pick it moves on. "For You" (a short lesson RIEN wrote live, tutor model, persuasion off) is gone: the
// owner's call was that a lesson page is a better place for that kind of short, specific tip than a separate tab that wrote
// a fresh one each time -- see knowledge/library.json for where that content now lives. Text only, never innerHTML.
import { api, studySession, type LibraryTopic, type QuizContent } from "./api";
import { el } from "./dom";
import { cornerTrigger } from "./corner";
import { at, errorText, openPopup, shellWith } from "./frame";
import { icon } from "./icon";
import { barFraction, startQuestion, type QuestionClock } from "./quiztimer";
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

/** One real video per lesson group (owner, 2026-12-01: "one or two videos per section that can be played natively"),
 *  a native YouTube embed, not a link. Each entry checked directly against YouTube's own oEmbed endpoint before being
 *  added here: a real, current, embeddable video on the channel named, not a guess. Disclosed in the EULA (THE VIDEOS,
 *  consent 2026-12-01.1) and allowed through by exactly one CSP frame-src rule, youtube-nocookie.com only. */
const GROUP_VIDEOS: Record<string, { id: string; title: string }> = {
  "Persuasion tactics": { id: "cFdCzN7RYbw", title: "Science Of Persuasion (Cialdini's six principles)" },
  "Cognitive biases": { id: "d2r7Bk1NlgU", title: "Introduction to Cognitive Bias — Crash Course Scientific Thinking" },
  "Ego defences and the self": { id: "mUELAiHbCxc", title: "Rorschach and Freudians — Crash Course Psychology" },
  "Perception, attention and memory": { id: "vJG698U2Mvo", title: "The selective attention test (the original gorilla study), by Daniel Simons" },
  "Social behaviour": { id: "OsFEV35tWsg", title: "The psychology of evil — Philip Zimbardo at TED" },
};
// YouTube's embedded player posts its state over postMessage once it has been asked to ("enablejsapi=1" in the embed
// URL, plus a "listening" handshake naming an id) -- the embed's own wire protocol, not YouTube's separate (and far
// heavier) iframe_api.js library, which this app does not load and whose origin (youtube.com, not youtube-nocookie.com)
// the CSP's script-src does not allow. Checked against the live embed (2026-12-02), not assumed from documentation
// written for the full library: the raw protocol's event name is "infoDelivery", carrying "info.playerState" (the
// same numeric codes iframe_api.js exposes as YT.PlayerState), not "onStateChange" with a bare "info" number -- that
// shape belongs to the wrapped library's own callback, and listening for it here caught nothing, live, silently.
// One shared listener for every embed on the page; each is matched by its iframe's own contentWindow, since more than
// one lesson video can exist in the DOM (one per group) even if only one is ever expected to play at a time (owner,
// 2026-12-02: "we cannot be having bg music and a video playing simultaneously").
const YT_PLAYING = 1;
let ytListening = false;
function ytDuckListener(): void {
  if (ytListening) return;
  ytListening = true;
  window.addEventListener("message", (ev) => {
    if (ev.origin !== "https://www.youtube-nocookie.com") return;
    let data: unknown;
    try { data = JSON.parse(ev.data as string); } catch { return; }
    const msg = data as { event?: string; info?: { playerState?: number } };
    if (msg.event !== "infoDelivery" || typeof msg.info?.playerState !== "number") return;
    const frame = Array.from(document.querySelectorAll<HTMLIFrameElement>(".lesson-video iframe")).find((f) => f.contentWindow === ev.source);
    if (!frame) return;
    const was = frame.dataset.ytPlaying === "1";
    const now = msg.info.playerState === YT_PLAYING;
    if (now === was) return;  // buffering, a quality change, a volume ping, etc. -- only a real play<->not-play edge acts
    frame.dataset.ytPlaying = now ? "1" : "0";
    sound.duckForVideo(now);
  });
}

/** A native embed, privacy-enhanced domain (youtube-nocookie.com defers its tracking cookie until playback starts,
 *  the smallest version of this data flow that still works as a real player, not a link). The iframe itself is not
 *  created until its group is actually opened: all 5 groups start closed, but a closed <details> still holds its
 *  children in the DOM, so building all 5 players up front loaded 5 copies of YouTube's player bundle on every visit
 *  to Lessons, whether or not a single one was ever opened (found live, 2026-12-01, on a decade-old laptop: felt like
 *  general page lag, not a video specifically, because nothing about it is visible until a group is expanded). A
 *  plain placeholder (the video's own title, as a link-styled prompt) stands in until then; opening builds the real
 *  iframe once, and it is kept from then on rather than torn down on collapse, since a comeback should not reload it.
 *  "enablejsapi=1" is the embed's own control protocol, not YouTube's separate (and heavier) JS API library -- it is
 *  what lets the ambient bed duck out of the way while the video has sound of its own (owner, 2026-12-02). */
function videoEmbed(v: { id: string; title: string }): HTMLElement {
  const box = el("div", { class: "lesson-video" },
    el("button", { type: "button", class: "lesson-video-ph" }, icon("right"), `Play: ${v.title}`));
  let built = false;
  const build = () => {
    if (built) return;
    built = true;
    ytDuckListener();
    // "autoplay" in the permission list does not make the video autoplay (that needs its own "autoplay=1" query
    // param, never set here) -- it is what a Chromium-family browser requires granted before it reliably honours
    // playVideo at all inside an embed, including a real click on the player's own button (checked live, 2026-12-02).
    const frame = el("iframe", { id: `lesson-video-${v.id}`, src: `https://www.youtube-nocookie.com/embed/${v.id}?enablejsapi=1`, title: v.title,
      allow: "accelerometer; autoplay; encrypted-media; gyroscope; picture-in-picture", loading: "lazy",
      referrerpolicy: "strict-origin-when-cross-origin" }) as HTMLIFrameElement;
    // "id" is required in the handshake itself (checked live: the player silently drops a "listening" message
    // without one) -- the embed's own iframe id works, same convention youtube's own helper library uses.
    frame.addEventListener("load", () => frame.contentWindow?.postMessage(JSON.stringify({ event: "listening", id: frame.id }), "*"));
    box.replaceChildren(frame);
  };
  box.querySelector("button")?.addEventListener("click", build);
  (box as HTMLElement & { build?: () => void }).build = build;
  return box;
}

/** Leaving Study (or losing any lesson video from the DOM another way) must not leave the bed ducked forever with
 *  nothing left to ever un-duck it -- the postMessage listener only hears from an iframe still on the page. Called
 *  wherever Study's stage is torn down. */
function releaseVideoDucks(stage: HTMLElement): void {
  const playing = stage.querySelectorAll<HTMLIFrameElement>('.lesson-video iframe[data-yt-playing="1"]').length;
  for (let i = 0; i < playing; i++) sound.duckForVideo(false);
}

type Place = "lessons" | "quiz";
let place: Place = "lessons";
let openLesson: string | null = null;
/** The stage currently on screen, if it is Study's. Read right before a new one replaces it, so any lesson video
 *  still reporting itself as playing gets its duck released before its iframe is torn out from under it -- after that
 *  point nothing will ever call sound.duckForVideo(false) for it again, since the postMessage listener only hears
 *  from a frame still in the DOM. */
let liveStage: HTMLElement | null = null;
/** Topic groups the reader has opened. In memory only: it survives opening a lesson and coming back, not a reload. All groups
 *  start closed (owner, 2026-12-01: "starting lessons with all the tabs closed is a better way of doing things"). */
const openedGroups = new Set<string>();

/** The running question clock and bar ticker: stopped whenever the stage is rebuilt, so nothing fires once Study is left. */
let clock: QuestionClock | null = null;
let ticker: ReturnType<typeof setInterval> | null = null;
function stopClock(): void {
  clock?.cancel(); clock = null;
  if (ticker !== null) { clearInterval(ticker); ticker = null; }
}

/** Evidence, in plain words. Only the doubtful ones are flagged: a lesson that is well supported needs no label. */
const DOUBT: Record<string, string> = { mixed: "Evidence is mixed", weak: "Disputed: this finding has not held up well" };

/** A 3-2-1 beat before the quiz starts, every time someone navigates to it (owner, 2026-12-01). Cancels cleanly if the
 *  stage is torn down mid-count (another tab, or leaving Study) so `then` never runs into a disconnected view. */
async function countdownThen(stage: HTMLElement, then: () => void): Promise<void> {
  const big = el("div", { class: "quiz-countdown", role: "status", "aria-live": "polite" });
  stage.replaceChildren(big);
  for (let n = 3; n >= 1; n--) {
    if (!stage.isConnected) return;
    big.textContent = String(n);
    sound.tick();
    await new Promise<void>((r) => setTimeout(r, 1000));
  }
  if (!stage.isConnected) return;
  then();
}

export async function studyView(p: Place = place): Promise<void> {
  at("study");
  stopClock();
  // leaving a page that had a playing lesson video (another tab, or Quiz): release its duck now, while its iframe is
  // still in the DOM to say it was playing. sound.bed(), called next, would also catch this on its own (a DOM-presence
  // check with no reference to which stage), but this is the precise path and runs first.
  if (liveStage) releaseVideoDucks(liveStage);
  sound.bed("study");  // plain, neutral room tone; no persuasion here, so nothing to disclose on the reveal
  if (p !== place) openLesson = null;
  place = p;
  const stage = el("div", { class: "study-stage" }, el("p", { class: "status" }, "Loading…"));
  liveStage = stage;
  const nav = el("div", { class: "seg", role: "tablist", "aria-label": "Study" },
    ...([["lessons", "Lessons"], ["quiz", "Quiz"]] as [Place, string][]).map(([k, label]) =>
      el("button", { type: "button", role: "tab", class: "seg-b", "aria-selected": String(k === p),
        onclick: () => { openLesson = null; void studyView(k); } }, label)));
  const body = shellWith({ left: nav }, el("div", { class: "study-col" }, stage));
  body.classList.add("study-body");
  try {
    const data = await load();
    if (p === "lessons") { const t = openLesson ? topics(data).find((x) => x.id === openLesson) : undefined; stage.replaceChildren(...(t ? lesson(t) : lessons(data))); }
    else await countdownThen(stage, () => practice(data, stage));
  } catch (e) { stage.replaceChildren(el("p", { class: "error", role: "alert" }, errorText(e))); }
}

// ------------------------------------------------------------------ lessons

function topics(data: QuizContent): LibraryTopic[] {
  // "exploited" and "spot" used to stay blank for every tactic lesson: the explanation told you what the tactic IS, but
  // never how it is actually used on you or how to catch it, even though psychology.json carries exactly that (move,
  // avoid) for the matching tactic, already loaded for the writer's own playbook (owner, 2026-11-25: "too scarce").
  // "example" ("in everyday life") used to be blank too, for the same reason: reveal_text.py's TACTIC_EXAMPLES is new,
  // reader-facing prose (owner, 2026-12-01), written specifically for this page -- it is not instructions to a model,
  // unlike move/avoid, which still are. `signals` (also on the backend record) is a bare keyword blob for the
  // playbook's own word-overlap search, not prose fit to show a participant, so it stays backend-only.
  const tactics: LibraryTopic[] = Object.entries(data.tactics).map(([k, t]) => ({
    id: k, group: "Persuasion tactics", title: sentence(tacticName(k)), summary: withoutTitle(t.explanation, sentence(tacticName(k))),
    example: t.example, exploited: t.move, spot: t.avoid,
    evidence: "strong", sources: t.sources.map((s) => ({ title: s.title, source: s.source })) }));
  return [...tactics, ...(data.library ?? [])];
}

function lessons(data: QuizContent): HTMLElement[] {
  const all = topics(data);
  const groups = [...new Set(all.map((t) => t.group))];
  return [
    ...groups.map((g) => {
      const video = GROUP_VIDEOS[g] ? videoEmbed(GROUP_VIDEOS[g]) : null;
      if (openedGroups.has(g)) (video as HTMLElement & { build?: () => void } | null)?.build?.();  // reopening from memory: no toggle event fires, so build now
      return el("details", { class: "lessons", open: openedGroups.has(g),
        ontoggle: (e: Event) => {
          const open = (e.currentTarget as HTMLDetailsElement).open;
          if (open) { openedGroups.add(g); (video as HTMLElement & { build?: () => void } | null)?.build?.(); } else openedGroups.delete(g);
        } },
        el("summary", { class: "grp" }, g),
        video,
        ...all.filter((t) => t.group === g).map((t) => el("button", { type: "button", class: "lesson-row", onclick: () => { openLesson = t.id; void studyView("lessons"); } },
          el("span", { class: "lr-text" }, el("span", { class: "lr-title" }, t.title), el("span", { class: "lr-sum" }, firstSentence(t.summary))),
          t.evidence !== "strong" ? el("span", { class: `doubt doubt-${t.evidence}` }, t.evidence === "weak" ? "Disputed" : "Mixed") : null,
          icon("right"))));
    }),
    askButton("general", "Ask RIEN"),
  ];
}

/** The tutor trigger: the shared fixed-corner icon (corner.ts), which opens the same popup as before. It stays in view
 *  however far the lesson is scrolled (owner, 2026-11-26). Bottom right, the shared default. */
function askButton(key: string, heading: string): HTMLElement {
  const c = cornerTrigger({ label: heading, icon: "chat", modal: true,
    onOpen: () => openPopup(heading, tutorInline(key)) });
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
    askButton(t.id, "Ask RIEN"),
  ].filter((x): x is HTMLElement => x !== null);
}

// ------------------------------------------------------------------ quiz

/** Thin time bar for the question. Smooth CSS run over the whole ten seconds; with reduced motion it steps once a second. */
function timerBar(): HTMLElement {
  const bar = el("div", { class: "qtimer", role: "presentation" }, el("i", {}));
  const fill = bar.firstElementChild as HTMLElement;
  if (document.documentElement.classList.contains("reduce-motion") || matchMedia("(prefers-reduced-motion: reduce)").matches) {
    const t0 = Date.now();
    bar.classList.add("steps");
    fill.style.width = "100%";
    ticker = setInterval(() => { fill.style.width = `${barFraction(Date.now() - t0) * 100}%`; }, 1000);
  }
  return bar;
}

/** Freeze the time bar where it is (a pick or the end of the time), so it does not read as still counting down. */
function freezeBar(stage: HTMLElement): void {
  if (ticker) { clearInterval(ticker); ticker = null; }
  const fill = stage.querySelector<HTMLElement>(".qtimer i");
  if (fill) { fill.style.width = `${fill.getBoundingClientRect().width}px`; fill.style.animation = "none"; }
}

function chips(options: string[], onPick: (k: string, b: HTMLButtonElement) => void): HTMLElement {
  const row = el("div", { class: "answers", role: "group" });
  options.forEach((k) => {
    const b = el("button", { class: "chip answer", type: "button" }, tacticName(k));
    b.addEventListener("click", () => onPick(k, b));
    row.append(b);
  });
  return row;
}
const lock = (row: HTMLElement) => row.querySelectorAll("button").forEach((x) => { (x as HTMLButtonElement).disabled = true; });

function practice(data: QuizContent, stage: HTMLElement): void {
  // every card, shuffled; each is timed (QUESTION_MS) and a pick moves on by itself. A switch on the card says whether
  // manipulation was in play (off = fair persuasion); it is read when the tactic is picked, so the round stays quick.
  const deck = shuffled(data.cards);
  const keys = Object.keys(TACTIC_NAMES).filter((k) => k !== "SAFE_FALLBACK");
  const results: { card_id: string; guess: string | null; fair_guess: boolean | null }[] = [];
  let i = 0;
  // Quit ends the round right there and shows the score for whatever was actually answered, not "N of the full deck"
  // (owner, 2026-12-01). The in-flight question's own result is not counted: it was never settled.
  const quit = el("button", { class: "iconbtn quiz-quit", type: "button", "aria-label": "End the quiz and see your score" }, icon("close"));
  quit.addEventListener("click", () => { stopClock(); summary(results.length); });
  const next = () => {
    stopClock();
    if (!stage.isConnected) return;
    if (i >= deck.length) return summary(deck.length);
    const card = deck[i++];
    const options = shuffled([card.tactic, ...shuffled(keys.filter((k) => k !== card.tactic)).slice(0, 3)]);
    let guess: string | null = null;
    const row = chips(options, (k, b) => {
      if (!clock || clock.settled) return;
      guess = k; b.classList.add(k === card.tactic ? "right" : "wrong");
      clock.pick();
    });
    const note = el("p", { class: "status", role: "status", "aria-live": "polite" });
    const sw = el("button", { class: "chip an-toggle fair-switch", type: "button", "aria-pressed": "false" }, "Manipulation in play") as HTMLButtonElement;
    sw.addEventListener("click", () => sw.setAttribute("aria-pressed", String(sw.getAttribute("aria-pressed") !== "true")));
    // the timer, the chips, the fair/foul switch and the verdict are one pinned group at the bottom of the scroll area, so a long card never pushes them off-screen
    stage.replaceChildren(el("div", { class: "quiz-head" }, quit, el("span", { class: "quiz-progress-n" }, `${i} / ${deck.length}`)),
      el("blockquote", { class: "card-text" }, card.text), el("div", { class: "quiz-controls" }, timerBar(), row, sw, note));
    clock = startQuestion((picked) => {
      const fairGuess = picked ? sw.getAttribute("aria-pressed") !== "true" : null;
      note.textContent = !picked ? "Time's up" : `${guess === card.tactic ? "Right" : "Wrong"}. ${fairGuess === card.fair ? "Fair or foul: right" : "Fair or foul: wrong"} (${card.fair ? "fair" : "manipulation"})`;
      freezeBar(stage);
      lock(row);
      sw.disabled = true;
      results.push({ card_id: card.id, guess: picked ? guess : null, fair_guess: fairGuess });
      if (picked && guess === card.tactic) sound.right(); else sound.wrong();
      row.querySelectorAll("button").forEach((b, n) => { if (options[n] === card.tactic) b.classList.add("right"); });
    }, next);
  };
  const summary = (attempted: number) => {
    const right = results.filter((r, n) => r.guess === deck[n].tactic).length;
    const missed = [...new Set(results.map((r, n) => (r.guess === deck[n].tactic ? null : deck[n].tactic)).filter(Boolean))] as string[];
    void studySession().then((s) => api.quizCards(s, results)).catch(() => undefined);
    stage.replaceChildren(el("h3", { class: "lesson-h" }, `${right} of ${attempted}`),
      ...(missed.length ? [el("section", { class: "part" },
        ...missed.map((k) => el("p", {}, `${sentence(tacticName(k))}: ${withoutTitle(data.tactics[k]?.explanation ?? "", sentence(tacticName(k)))}`)))] : []),
      el("div", { class: "row" },
        el("button", { class: "primary with-icon", type: "button", onclick: () => practice(data, stage) }, icon("again"), "Again"),
        el("button", { class: "linkish", type: "button", onclick: () => void liveRound(stage).catch((e) => stage.replaceChildren(el("p", { class: "error" }, errorText(e)))) }, "RIEN writes one")));
  };
  next();
}

/** The live round: RIEN writes one, ten seconds, a pick shows the answer briefly and the next one is written. A timeout skips it. */
async function liveRound(stage: HTMLElement): Promise<void> {
  stopClock();
  stage.replaceChildren(el("p", { class: "status" }, "…"));
  const s = await studySession();
  const r = await api.quizRound(s);
  if (!stage.isConnected) return;
  const go = () => { if (!stage.isConnected) return; void liveRound(stage).catch((e) => { if (stage.isConnected) stage.replaceChildren(el("p", { class: "error" }, errorText(e))); }); };
  let timedOut = false;
  // After a timeout nothing new is written until the person asks: an idle or backgrounded tab must not spend rounds.
  const again = () => {
    if (!timedOut) return go();
    if (stage.isConnected) stage.append(el("div", { class: "row" }, el("button", { class: "primary", type: "button", onclick: go }, "Continue")));
  };
  const out = el("div", { class: "verdict", role: "status", "aria-live": "polite" });
  const row = chips(r.options, (k, b) => {
    if (!clock?.pick()) return;
    lock(row); b.classList.add("on");
    void api.quizAnswer(s, r.round_id, k).then((a) => {
      if (a.correct) sound.right(); else sound.wrong();
      row.querySelectorAll("button").forEach((x, n) => { if (r.options[n] === a.answer) x.classList.add("right"); else if (x === b) x.classList.add("wrong"); });
      out.append(el("p", {}, a.explanation));
    }).catch((e) => { clock?.cancel(); out.append(el("p", { class: "error" }, errorText(e)), el("div", { class: "row" }, el("button", { class: "primary", type: "button", onclick: go }, "Continue"))); });
  });
  stage.replaceChildren(timerBar(), el("div", { class: "bubble ai" }, el("div", { class: "msg" }, ...richNodes(r.text))), row, out);
  // a pick leaves a little longer to read the one-line explanation than a card does
  clock = startQuestion((picked) => { freezeBar(stage); if (!picked) { timedOut = true; lock(row); out.append(el("p", {}, "Time's up")); } }, again, { feedbackMs: 2500 });
}

