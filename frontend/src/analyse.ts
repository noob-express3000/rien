// ANALYSE (owner, 2026-11-21): a menu place of its own. Paste a conversation from anywhere, or load a .txt export, and Rien, with
// its persuasion switched off, marks the lines that use a technique. One pass. Nothing is kept: the server analyses it in memory and
// keeps only sizes and the labels it found. Text only, never innerHTML.
import { api, studySession, type Analysis } from "./api";
import { el } from "./dom";
import { at, errorText, shell } from "./frame";
import { icon } from "./icon";
import { sound } from "./sound";

const MAX = 8000;
let draft = "";  // what is in the box survives moving around the menu (this tab only)
let lastResult: Analysis | null = null;
/** The server masks with {EMAIL}, {PHONE}, {NUMBER}; show them as plain words. */
const shown = (t: string): string => t.replace(/\{(EMAIL|PHONE|NUMBER)\}/g, (_, k: string) => `[${k.toLowerCase()} hidden]`);

export async function analyseView(): Promise<void> {
  at("analyse");
  const box = el("textarea", { id: "analyse-text", rows: 12, maxLength: 12000, spellcheck: false, "aria-label": "The chat to analyse",
    placeholder: "Paste a conversation here, one message per line, like:\nSam: it's only today, after that it's gone\nAlex: I'm not sure" });
  box.value = draft;
  const count = el("span", { class: "an-count", "aria-live": "polite" });
  const file = el("input", { type: "file", accept: ".txt,text/plain", class: "an-file-input", id: "analyse-file", "aria-label": "Load a .txt file" });
  const fileBtn = el("label", { class: "chip an-file", for: "analyse-file" }, "Load a .txt file");
  const go = el("button", { class: "primary", type: "button" }, "Analyse");
  const msg = el("p", { class: "error", role: "alert" });
  const out = el("section", { class: "an-out", "aria-live": "polite" });

  const update = () => {
    draft = box.value;
    const n = box.value.trim().length;
    count.textContent = `${n.toLocaleString()} / ${MAX.toLocaleString()}`;
    count.classList.toggle("over", n > MAX);
    go.disabled = n === 0 || n > MAX;
  };
  box.addEventListener("input", update);
  file.addEventListener("change", async () => {
    const f = file.files?.[0];
    file.value = "";
    if (!f) return;
    if (f.size > 200_000) { msg.textContent = "That file is too big. Export a shorter part of the chat, or paste it."; return; }
    msg.textContent = "";
    box.value = (await f.text()).replace(/\r\n/g, "\n").trim();
    update();
    box.focus();
  });
  go.addEventListener("click", async () => {
    msg.textContent = "";
    go.disabled = true; box.disabled = true;
    out.replaceChildren(el("p", { class: "status", role: "status" }, "Rien is reading it…"));
    try {
      const s = await studySession();
      lastResult = await api.analyse(s, box.value);
      sound.reply();
      draw(lastResult);
      out.scrollIntoView({ block: "start", behavior: "smooth" });
    } catch (e) {
      out.replaceChildren();
      msg.textContent = errorText(e);
    } finally { box.disabled = false; update(); }
  });

  const draw = (r: Analysis) => {
    const parts: Node[] = [el("h3", { class: "an-h" }, "What it found")];
    if (r.summary) parts.push(el("p", { class: "an-sum" }, r.summary));
    if (!r.findings.length) parts.push(el("p", {}, "No clear technique stood out in this chat."));
    for (const f of r.findings) {
      parts.push(el("article", { class: "an-find" },
        el("p", { class: "an-label" }, el("span", { class: "an-tag" }, f.name), el("span", { class: "an-who" }, f.speaker)),
        el("blockquote", {}, shown(f.quote)),
        el("p", {}, shown(f.why)),
        f.other_reading ? el("p", { class: "an-other" }, el("span", { class: "k" }, "Another reading: "), f.other_reading) : null));
    }
    if (r.push_back.length) {
      parts.push(el("h3", { class: "an-h" }, "How to push back"),
        el("dl", { class: "an-push" }, ...r.push_back.flatMap((p) => [el("dt", {}, p.name), el("dd", {}, p.how)])));
    }
    out.replaceChildren(...parts);
  };

  shell(el("div", { class: "study-col an" },
    el("h2", { class: "view-h" }, "Analyse"),
    el("p", { class: "lead" }, "Paste a conversation from anywhere, or load a .txt export, and Rien will mark where persuasion techniques were used."),
    box,
    el("div", { class: "an-row" }, fileBtn, file, count, go),
    el("p", { class: "an-note" }, icon("lock"),
      "It is analysed and then discarded: nothing is kept. Email addresses and phone numbers are masked first. It includes the other "
      + "person's messages, so only use chats you are part of."),
    msg, out));
  update();
  if (lastResult) draw(lastResult);
}
