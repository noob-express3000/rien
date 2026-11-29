// "Ask RIEN about this" on an Analyse result (owner, 2026-11-28): free questions about the analysis on screen. The same small chat
// box as the Study tutor (tutor.ts), opened from the same fixed corner icon. Unlike the tutor it is about THIS chat, so each question
// carries the chat and the findings; the server masks them and gives them stand-in names before any model sees them, and puts the
// real names back in the answer. The server has no memory of the last question, so a follow-up works because this page sends the last
// few turns of the thread back with each question (askBody). The thread lives in memory only, ends with the result, and nothing is stored. Text only, never innerHTML.
import { api, studySession } from "./api";
import { askBody, ASK_MAX_QUESTION } from "./askpayload";
import { el } from "./dom";
import { errorText, openPopup } from "./frame";
import { cornerTrigger } from "./corner";
import { icon } from "./icon";
import { richNodes } from "./rich";
import { sound } from "./sound";
import type { Finding } from "./api";

interface Line { role: "you" | "rien"; text: string }

/** What the box is about: the chat as pasted, the findings shown, the job they came from. */
export interface AskContext { jobId: string; text: string; findings: Finding[] }

const threads = new Map<string, Line[]>();  // per analysis (job id), in memory only; a new analysis starts a new thread

function askBox(c: AskContext): HTMLElement {
  const thread = threads.get(c.jobId) ?? [];
  threads.set(c.jobId, thread);
  const log = el("div", { class: "ask-log", role: "log", "aria-live": "polite" });
  const input = el("textarea", { rows: 1, maxLength: ASK_MAX_QUESTION, placeholder: "Ask about this analysis…", "aria-label": "Your question" });
  const send = el("button", { class: "primary send", type: "submit", "aria-label": "Ask" }, icon("send"));
  const note = el("p", { class: "error ask-err", role: "alert" });
  const say = (t: Line) => {
    log.append(el("div", { class: `bubble ${t.role === "you" ? "me" : "ai"}` }, el("div", { class: "msg" }, ...(t.role === "rien" ? richNodes(t.text) : [t.text]))));
  };
  const grow = () => { input.style.height = "auto"; input.style.height = `${Math.min(input.scrollHeight, 120)}px`; };
  input.addEventListener("input", grow);
  input.addEventListener("keydown", (ev) => { if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); form.requestSubmit(); } });

  const form = el("form", { class: "composer ask-form" }, input, send);
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const text = input.value.trim();
    if (!text || send.disabled) return;
    note.textContent = "";
    const earlier = thread.slice();  // what was said before this question: sent back as its history
    const turn: Line = { role: "you", text };
    thread.push(turn); say(turn);
    input.value = ""; grow(); send.disabled = true; input.disabled = true;
    const typing = el("div", { class: "bubble ai typing", "aria-label": "Rien is typing" }, el("p", { class: "caret" }, ""));
    log.append(typing);
    typing.scrollIntoView({ block: "nearest" });
    try {
      const s = await studySession();
      const r = await api.analyseAsk(s, c.jobId, askBody(text, c.text, c.findings, earlier));
      typing.remove();
      const reply: Line = { role: "rien", text: r.text };
      thread.push(reply); say(reply); sound.reply();
      log.lastElementChild?.scrollIntoView({ block: "nearest" });
    } catch (e) {
      typing.remove(); thread.pop(); log.lastElementChild?.remove();
      input.value = text; grow();
      note.textContent = errorText(e);
    } finally { send.disabled = false; input.disabled = false; input.focus({ preventScroll: true }); }
  });

  thread.forEach(say);
  return el("section", { class: "ask", "aria-label": "Ask RIEN about this analysis" }, log, note, form);
}

/** The corner icon that opens the box, for the results view. Same trigger and popup as Study's "Ask RIEN". */
export function analyseAskTrigger(c: AskContext): HTMLElement {
  const label = "Ask RIEN about this";
  const t = cornerTrigger({ label, icon: "chat", modal: true, onOpen: () => openPopup(label, askBox(c)) });
  t.button.title = label;
  return t.root;
}

/** The thread ends with the result: called when a new analysis starts or the result is cleared. */
export function forgetAsks(): void { threads.clear(); }
