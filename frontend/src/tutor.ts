// Ask RIEN: the Study tutor (owner, 2026-11-18; stripped to the bare box 2026-11-26: no starter chips, no description), inline at the foot of a lesson (owner, 2026-11-20: Study "doesn't look
// professional... too much going on", so no floating button and no corner pane). Rien with the persuasion engine off: it explains
// how persuasion and the mind work, from the library, and is not tied to your chat. Nothing is stored on the server; the browser
// sends the last few exchanges with each question. Text only, never innerHTML.
import { api, studySession, type TutorTurn } from "./api";
import { el } from "./dom";
import { errorText } from "./frame";
import { icon } from "./icon";
import { richNodes } from "./rich";
import { sound } from "./sound";

const MAX = 600;  // characters per question (the server allows the same)
const histories = new Map<string, TutorTurn[]>();  // per lesson; kept while the tab is open, not across a reload

/** A short conversation with the tutor about one lesson (`key`), or about anything (`key` = "general"). */
export function tutorInline(key: string): HTMLElement {
  const history = histories.get(key) ?? [];
  histories.set(key, history);
  const log = el("div", { class: "ask-log", role: "log", "aria-live": "polite" });
  const input = el("textarea", { rows: 1, maxLength: MAX, placeholder: "Ask…", "aria-label": "Your question" });
  const send = el("button", { class: "primary send", type: "submit", "aria-label": "Ask" }, icon("send"));
  const note = el("p", { class: "error ask-err", role: "alert" });
  const say = (t: TutorTurn) => {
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
    const turn: TutorTurn = { role: "you", text };
    history.push(turn); say(turn);
    input.value = ""; grow(); send.disabled = true; input.disabled = true;
    const typing = el("div", { class: "bubble ai typing", "aria-label": "Rien is typing" }, el("p", { class: "caret" }, ""));
    log.append(typing);
    typing.scrollIntoView({ block: "nearest" });
    try {
      const s = await studySession();
      const r = await api.tutor(s, text, history.slice(-7, -1));
      typing.remove();
      const reply: TutorTurn = { role: "rien", text: r.text };
      history.push(reply); say(reply); sound.reply();
      log.lastElementChild?.scrollIntoView({ block: "nearest" });
    } catch (e) {
      typing.remove(); history.pop(); log.lastElementChild?.remove();
      input.value = text; grow();
      note.textContent = errorText(e);
    } finally { send.disabled = false; input.disabled = false; input.focus({ preventScroll: true }); }
  });

  history.forEach(say);
  return el("section", { class: "ask", "aria-label": "Ask RIEN" }, log, note, form);
}
