// Ask RIEN: the Study tutor (owner, 2026-11-18). A small pane in the corner of Study, folded to a button until opened. Rien
// with the persuasion engine off: it explains how persuasion and the mind work, from the library, and is not tied to your chat.
// Nothing is stored on the server; the browser sends the last few exchanges with each question. Text only, never innerHTML.
import { api, studySession, type TutorTurn } from "./api";
import { el } from "./dom";
import { errorText } from "./frame";
import { icon } from "./icon";
import { richNodes } from "./rich";
import { sound } from "./sound";

const history: TutorTurn[] = [];  // this tab only; survives switching Study tabs, not a reload
let open = false;
const MAX = 600;  // characters per question (the server allows the same)
const STARTERS = ["Why does anchoring work even when I know the number is made up?", "What is projection, in plain words?",
  "How do scammers use urgency?", "Which famous psychology findings did not replicate?"];

/** The pane, built fresh for each Study screen from the kept history. */
export function tutorPane(): HTMLElement {
  const log = el("div", { class: "tutor-log", role: "log", "aria-live": "polite" });
  const input = el("textarea", { rows: 1, maxLength: MAX, placeholder: "Ask about a tactic, a bias, a defence…", "aria-label": "Ask RIEN" });
  const send = el("button", { class: "primary send", type: "submit", "aria-label": "Ask" }, icon("send"));
  const note = el("p", { class: "error tutor-err", role: "alert" });
  const say = (t: TutorTurn) => {
    log.append(el("div", { class: `bubble ${t.role === "you" ? "me" : "ai"}` }, el("p", {}, ...(t.role === "rien" ? richNodes(t.text) : [t.text]))));
    log.scrollTop = log.scrollHeight;
  };
  const starters = () => el("div", { class: "tutor-start" }, el("p", { class: "k" }, "Ask anything about how people are moved. For example:"),
    ...STARTERS.map((q) => el("button", { class: "chip", type: "button", onclick: () => { input.value = q; form.requestSubmit(); } }, q)));
  const draw = () => { log.replaceChildren(); if (!history.length) log.append(starters()); else history.forEach(say); };
  const grow = () => { input.style.height = "auto"; input.style.height = `${Math.min(input.scrollHeight, 120)}px`; };
  input.addEventListener("input", grow);
  input.addEventListener("keydown", (ev) => { if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); form.requestSubmit(); } });

  const form = el("form", { class: "composer tutor-form" }, input, send);
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const text = input.value.trim();
    if (!text || send.disabled) return;
    note.textContent = "";
    if (!history.length) log.replaceChildren();
    const turn: TutorTurn = { role: "you", text };
    history.push(turn); say(turn);
    input.value = ""; grow(); send.disabled = true; input.disabled = true;
    const typing = el("div", { class: "bubble ai typing", "aria-label": "Rien is typing" }, el("p", { class: "caret" }, ""));
    log.append(typing); log.scrollTop = log.scrollHeight;
    try {
      const s = await studySession();
      const r = await api.tutor(s, text, history.slice(-7, -1));
      typing.remove();
      const reply: TutorTurn = { role: "rien", text: r.text };
      history.push(reply); say(reply); sound.reply();
    } catch (e) {
      typing.remove(); history.pop(); log.lastElementChild?.remove();
      if (!history.length) draw();
      input.value = text; grow();
      note.textContent = errorText(e);
    } finally { send.disabled = false; input.disabled = false; input.focus(); }
  });

  const head = el("div", { class: "tutor-head" }, el("h3", { id: "tutor-h" }, "Ask RIEN"),
    el("button", { type: "button", class: "iconbtn", "aria-label": "Fold the tutor away", onclick: () => toggle(false) }, icon("close")));
  const panel = el("div", { class: "tutor-panel", role: "region", "aria-labelledby": "tutor-h" }, head,
    el("p", { class: "k tutor-sub" }, "Persuasion engine off. It teaches; it does not work on you."), log, note, form);
  const fab = el("button", { type: "button", class: "tutor-fab", "aria-label": "Ask RIEN", "aria-expanded": "false", onclick: () => toggle(true) },
    icon("chat"), el("span", {}, "Ask RIEN"));
  const box = el("aside", { class: "tutor" }, panel, fab);
  const toggle = (on: boolean) => {
    open = on;
    box.classList.toggle("open", on);
    fab.setAttribute("aria-expanded", String(on));
    if (on) { draw(); input.focus(); } else fab.focus();
  };
  box.classList.toggle("open", open);
  if (open) draw();
  return box;
}
