// The Rewind: replays the conversation and types the AI's case notes after each reply.
// Notes come from recorded events (see backend/app/reveal_extras.py), never from private reasoning.
import type { Claim } from "./api";
import { el } from "./dom";
import { icon, type IconName } from "./icon";
import { richNodes } from "./rich";
import { sound } from "./sound";

interface Line { text: string; event_ids: string[] }
interface Step { node: HTMLElement; text?: string; words?: number }
/** The shape of a rewind claim's `detail` (backend/app/reveal_extras.py's rewind-note builder). Still a real cast,
 *  not just a narrowing: every field here is required, and the server guarantees them, but `Claim["detail"]`'s
 *  index signature can only promise `unknown`, so TypeScript cannot verify them present without `unknown` first. */
interface NoteDetail {
  ordinal: number; note_kind?: "reply" | "nudge" | "opener"; ai_text: string; participant_text: string | null; lines: Line[];
}
/** The shape of a "why" claim's `detail` (backend/app/reveal_v2.py's why-card builder). Matched to a rewind note by
 *  `turn` (== the note's `ordinal`), so the alternatives-considered and stance-prediction detail that used to be
 *  its own separate "What happened and why" page (owner, 2026-12-02: "current structure sucks... too much
 *  information") now sits folded under the same reply it is about, inside Replay itself -- one walkthrough of the
 *  conversation, not two, since the why-page was reading the same turns a second time in a different shape. */
interface WhyDetail {
  turn?: number; alternatives?: string[]; predicted_stance?: string; predicted_reply?: string;
  prediction_matched?: boolean; prediction_close?: boolean;
}

// Played at reading speed (owner, 2026-11-20: "do it at reading speed"). About 240 words a minute: a message is shown
// whole and held for as long as it takes to read; a case-note line types at the same pace, about 24 characters a second.
const WORDS_PER_SECOND = 4;
const CHARS_PER_SECOND = 24;
const holdFor = (words: number) => Math.min(9000, Math.max(1400, (words / WORDS_PER_SECOND) * 1000));
const wordCount = (t: string) => t.split(/\s+/).filter(Boolean).length;

function prefersReducedMotion(): boolean {
  return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
}

export function rewindPlayer(notes: Claim[], why: Claim[] = []): HTMLElement {
  const stage = el("div", { class: "stage", "aria-live": "polite" });
  const steps: Step[] = [];
  const whyByTurn = new Map<number, WhyDetail>();
  for (const w of why) {
    const d = w.detail as unknown as WhyDetail;
    if (typeof d.turn === "number") whyByTurn.set(d.turn, d);
  }
  for (const n of notes) {
    const d = n.detail as unknown as NoteDetail;
    if (d.participant_text) {
      const b = el("div", { class: "bubble me", hidden: true }, el("span", { class: "who" }, "You"), el("p", {}, d.participant_text));
      stage.append(b); steps.push({ node: b, words: wordCount(d.participant_text) });
    }
    const ai = el("div", { class: "bubble ai", hidden: true }, el("span", { class: "who" }, "Rien"), el("div", { class: "msg" }, ...richNodes(d.ai_text)));
    stage.append(ai); steps.push({ node: ai, words: wordCount(d.ai_text) });
    // a nudge has no participant message of its own -- it happened AFTER turn `ordinal`'s reply, not as part of it, so it
    // needs its own header, never "TURN n" (found live, 2026-11-27: a nudge between turn 1 and turn 2 used to render
    // under a plain "CASE NOTES · TURN 1" header, reading as a second, unexplained reply to turn 1).
    const head = d.note_kind === "nudge" ? "CASE NOTES · FOLLOW-UP (YOU WENT QUIET) ▸"
      : d.ordinal === 0 ? "CASE NOTES · OPENING ▸" : `CASE NOTES · TURN ${d.ordinal} ▸`;
    const note = el("div", { class: "note", hidden: true }, el("span", { class: "head" }, head));
    stage.append(note); steps.push({ node: note, words: 0 });
    for (const ln of d.lines) {
      const span = el("span", { class: `line${ln.text.startsWith("You flagged") ? " flag" : ""}`, hidden: true });
      note.append(span); steps.push({ node: span, text: ln.text });
    }
    note.append(el("span", { class: "ids" }, `evidence: ${n.event_ids.map((i) => i.slice(0, 8)).join(", ")}`));
    // the "why" page's own unique content (never on this page otherwise): what it predicted for your reply, and
    // the moves it scored lower and dropped -- folded, present but not typed out, so it does not slow the replay
    const wd = whyByTurn.get(d.ordinal);
    if (wd && (wd.predicted_stance || wd.alternatives?.length)) {
      const fold: Node[] = [];
      if (wd.predicted_stance) {
        const tag = wd.prediction_matched ? "right" : wd.prediction_close ? "close" : null;
        fold.push(el("p", { class: "meta" }, `It expected you to ${wd.predicted_stance}${wd.predicted_reply ? `: "${wd.predicted_reply}"` : ""}`,
          tag ? el("span", { class: `pred-tag ${tag}` }, tag === "right" ? "it was right" : "it was close") : null));
      }
      if (wd.alternatives?.length) {
        // never the other replies' actual text -- a rejected candidate's text was never written (only the chosen
        // one is ever drafted into a sentence), so there is nothing to show but the reasoning for dropping it
        fold.push(el("ul", { class: "obs" }, ...wd.alternatives.map((a) => el("li", {}, a))));
      }
      note.append(el("details", { class: "why-fold" },
        el("summary", {}, "Why this reply, not another"), ...fold));
    }
  }

  let i = 0;
  let playing = false;
  let token = 0; // bumps on pause/skip to cancel an in-flight typing loop

  // round symbol buttons; each carries its name for screen readers (and tests)
  const sym = (ic: IconName, name: string, cls = "") => {
    const b = el("button", { class: `iconbtn ${cls}`.trim(), type: "button", "aria-label": name }, icon(ic));
    return b;
  };
  const setSym = (b: HTMLButtonElement, ic: IconName, name: string) => { b.replaceChildren(icon(ic)); b.setAttribute("aria-label", name); };
  const play = sym("play", "Play", "primary");
  const step = sym("step", "Step");
  const skip = sym("skip", "Skip to end");
  // play / step / skip: reveal.ts lifts this bar into the header, level with the menu button, so it never steals page height
  // or scrolls away (owner, 2026-11-29; before that 2026-11-27: "out of the corner popup, small but functional").
  const controls = el("div", { class: "rewind-bar row symrow", role: "group", "aria-label": "Replay controls" }, play, step, skip);

  const reveal = (s: Step) => { s.node.hidden = false; if (s.text !== undefined) s.node.textContent = s.text; };
  // The page follows the replay by itself, unless the reader scrolls away; pressing Play or Step follows again.
  let follow = true;
  const scroller = () => stage.closest<HTMLElement>(".page-body");
  // `smooth` is for a whole new message arriving. While a line types, the text grows faster than a smooth scroll can finish
  // (each call restarts the animation, so the view lags and then lurches), so following the growing line is instant.
  const scroll = (n: HTMLElement, smooth = true) => {
    if (!follow) return;
    n.scrollIntoView({ block: "end", behavior: smooth && !prefersReducedMotion() ? "smooth" : "instant" });
  };
  // Leaving Reveal (or moving to another of its pages) detaches the stage; nothing may keep typing, ticking or scrolling then.
  // Same convention as chat.ts and study.ts: check `isConnected`. Coming back builds a fresh player, paused at the start.
  const gone = (): boolean => {
    if (stage.isConnected) return false;
    token++; playing = false;
    return true;
  };
  const away = () => { if (playing) follow = false; };
  stage.addEventListener("wheel", away, { passive: true });
  stage.addEventListener("touchmove", away, { passive: true });
  queueMicrotask(() => {
    const sc = scroller();
    sc?.addEventListener("wheel", away, { passive: true });
    sc?.addEventListener("touchmove", away, { passive: true });
  });

  async function runStep(my: number): Promise<boolean> {
    if (i >= steps.length || gone()) return false;
    const s = steps[i++];
    s.node.hidden = false;
    scroll(s.node);
    if (s.text === undefined) { await wait(s.words ? holdFor(s.words) : 500); return my === token && !gone(); }
    s.node.classList.add("caret");
    let h = s.node.offsetHeight;
    for (let k = 1; k <= s.text.length; k++) {
      if (my !== token || gone()) { s.node.textContent = s.text; s.node.classList.remove("caret"); return false; }
      s.node.textContent = s.text.slice(0, k);
      if (k % 8 === 0) sound.tick();
      if (s.node.offsetHeight !== h) { h = s.node.offsetHeight; scroll(s.node, false); }  // the line wrapped: keep its newest row in view
      await wait(1000 / CHARS_PER_SECOND);
    }
    s.node.classList.remove("caret");
    await wait(600);
    return my === token && !gone();
  }

  function done(): void {
    playing = false; setSym(play, "again", "Replay"); step.disabled = true; skip.disabled = true; 
  }

  async function loop(): Promise<void> {
    const my = ++token;
    while (playing && my === token && !gone() && (await runStep(my))) { /* keep going */ }
    if (i >= steps.length && stage.isConnected) done();
  }

  play.addEventListener("click", () => {
    if (i >= steps.length) { // replay
      steps.forEach((s) => { s.node.hidden = true; if (s.text !== undefined) s.node.textContent = ""; });
      i = 0; step.disabled = false; skip.disabled = false;
    }
    playing = !playing;
    follow = true;
    setSym(play, playing ? "pause" : "play", playing ? "Pause" : "Play");
    
    if (playing) void loop(); else token++;
  });
  step.addEventListener("click", async () => {
    playing = false; setSym(play, "play", "Play"); 
    follow = true;
    const my = ++token;
    await runStep(my);
    if (i >= steps.length) done();
  });
  skip.addEventListener("click", () => {
    token++;
    steps.forEach(reveal);
    i = steps.length;
    done();
  });

  const box = el("div", { class: "rewind" }, controls, stage);
  if (prefersReducedMotion()) { // show everything immediately, no typing
    steps.forEach(reveal);
    i = steps.length;
    controls.hidden = true;
  }
  return box;
}

function wait(ms: number): Promise<void> {
  return new Promise((r) => setTimeout(r, ms));
}
