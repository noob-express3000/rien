// ANALYSE (owner, 2026-11-21; long chats 2026-11-22): a menu place of its own. Paste a conversation from anywhere, or load a .txt
// export of up to 200,000 characters, and Rien, with its persuasion switched off, marks the lines that use a technique. Long chats
// are read in overlapping parts in the background, each part checked twice, then described as a whole; the page shows progress,
// then the whole conversation is shown back as a messenger window, with a flag on each message that has findings (owner, 2026-11-26:
// "it did not return the entire analysed conversation"); the summary, patterns, who used what, a timeline and every finding
// sit below it. Nothing is kept: the server holds the result only until this page collects it. Text only, never innerHTML.
import { ApiError, api, studySession, type Analysis, type Finding } from "./api";
import { el } from "./dom";
import { at, errorText, shell, sleep } from "./frame";
import { parseChat, placeFinding, speakerKey } from "./chatparse";
import { icon } from "./icon";
import { sound } from "./sound";

const MAX = 200_000;
const PART = 8000;
const SHOW = 25;  // findings shown before "show all"
let draft = "";  // what is in the box survives moving around the menu and Edit (kept in memory only, never stored)
let lastResult: Analysis | null = null;
let lastText = "";  // the chat lastResult was made from (the box may be edited since), so its messages and line numbers still match
let meKey: string | null = null;  // who the reader says they are in this analysis (a speakerKey); null = the first speaker, a guess
let running: { jobId: string; parts: number } | null = null;  // an analysis still running when the reader left the page
/** The server masks with {EMAIL}, {PHONE}, {NUMBER}; show them as plain words. */
const shown = (t: string): string => t.replace(/\{(EMAIL|PHONE|NUMBER)\}/g, (_, k: string) => `[${k.toLowerCase()} hidden]`);
const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : many}`;


// ------------------------------------------------------------------ the conversation

let closePop: () => void = () => {};

/** The findings on one message, in a popover pinned to its flag: the same look as the chat's flag popover (.flagpop, .fp-list).
 *  Only one is open at a time; Esc, a tap outside or the close button closes it and returns focus to the flag. */
function findingsPop(bubble: HTMLElement, opener: HTMLButtonElement, found: Finding[], scroller: HTMLElement): void {
  closePop();
  const close = () => {
    pop.remove();
    opener.setAttribute("aria-expanded", "false");
    document.removeEventListener("keydown", onKey, true);
    document.removeEventListener("pointerdown", onOutside, true);
    closePop = () => {};
  };
  const onKey = (ev: KeyboardEvent) => { if (ev.key === "Escape") { ev.stopPropagation(); close(); opener.focus(); } };
  const onOutside = (ev: Event) => { if (!pop.contains(ev.target as Node) && !opener.contains(ev.target as Node)) close(); };
  const row = (f: Finding) => el("div", { class: "fp-row an-fp" },
    el("span", { class: "an-tag" }, f.name),
    el("span", { class: "an-fp-why" }, shown(f.why)),
    f.other_reading ? el("span", { class: "an-fp-other" }, el("span", { class: "k" }, "Another reading: "), f.other_reading) : null);
  const closeB = el("button", { type: "button", class: "iconbtn corner-close", "aria-label": "Close findings", onclick: () => { close(); opener.focus(); } }, icon("close"));
  const pop: HTMLElement = el("div", { class: "flagpop an-pop", role: "dialog", "aria-label": `Findings on this message` },
    el("div", { class: "corner-pop-head" }, closeB), el("div", { class: "fp-list" }, ...found.map(row)));
  bubble.append(pop);
  const room = scroller.getBoundingClientRect().bottom - bubble.getBoundingClientRect().bottom;
  pop.classList.toggle("up", room < pop.offsetHeight + 12);
  pop.scrollIntoView({ block: "nearest" });
  opener.setAttribute("aria-expanded", "true");
  document.addEventListener("keydown", onKey, true);
  document.addEventListener("pointerdown", onOutside, true);
  closePop = close;
  closeB.focus({ preventScroll: true });
}

export async function analyseView(): Promise<void> {
  at("analyse");
  sound.bed(null);
  const box = el("textarea", { id: "analyse-text", rows: 12, maxLength: MAX + 10_000, spellcheck: false, "aria-label": "The chat to analyse",
    placeholder: "Sam: hello\nAlex: hi" });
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
    const parts = Math.max(1, Math.ceil(n / PART));
    count.textContent = n > PART ? `${n.toLocaleString()} / ${MAX.toLocaleString()} · ${plural(parts, "part")}`
      : `${n.toLocaleString()} / ${MAX.toLocaleString()}`;
    count.classList.toggle("over", n > MAX);
    go.disabled = n === 0 || n > MAX || !!running;
  };
  box.addEventListener("input", update);
  file.addEventListener("change", async () => {
    const f = file.files?.[0];
    file.value = "";
    if (!f) return;
    if (f.size > 1_000_000) { msg.textContent = "That file is too big. Export a shorter part of the chat, or paste it."; return; }
    msg.textContent = "";
    box.value = (await f.text()).replace(/\r\n/g, "\n").trim();
    update();
    box.focus();
  });

  /** Ask for the result about every 1.2 s, showing progress, until it is done (a long chat takes a minute or so). */
  const follow = async (jobId: string, parts: number) => {
    running = { jobId, parts };
    update();
    const bar = el("span", { class: "meter-fill" });
    const label = el("span", { class: "an-prog-l" }, parts > 1 ? `Reading part 0 of ${parts}…` : "Rien is reading it…");
    out.replaceChildren(el("div", { class: "an-prog", role: "status" }, label,
      el("span", { class: "meter-bar", "aria-hidden": "true" }, bar)));
    const s = await studySession();
    try {
      for (let tries = 0; tries < 200; tries++) {
        const st = await api.analysis(s, jobId);
        if (st.status === "DONE" && st.result) {
          lastResult = st.result;
          sound.reply();
          draw(st.result);
          return;
        }
        if (st.status === "FAILED") throw new Error(st.error ?? "the analysis failed; try again");
        const p = st.progress;
        if (p && p.total > 1) {
          label.textContent = p.done >= p.total ? "Putting it together…" : `Reading part ${Math.min(p.total, p.done + 1)} of ${p.total}…`;
          bar.style.setProperty("--v", `${Math.round((100 * p.done) / p.total)}%`);
        }
        await sleep(1200);
      }
      throw new Error("the analysis took too long; try again");
    } catch (e) {
      out.replaceChildren();
      msg.textContent = e instanceof ApiError ? e.message : e instanceof Error ? e.message : errorText(e);
    } finally {
      running = null;
      box.disabled = false;
      update();
    }
  };

  go.addEventListener("click", async () => {
    msg.textContent = "";
    go.disabled = true; box.disabled = true;
    try {
      const s = await studySession();
      lastText = box.value;
      meKey = null;  // a new analysis starts from the default again
      const job = await api.analyse(s, lastText);
      await follow(job.job_id, job.parts);
    } catch (e) {
      out.replaceChildren();
      msg.textContent = errorText(e);
      box.disabled = false;
      update();
    }
  });

  const findingCard = (f: Finding, show?: () => void) => el("article", { class: "an-find" },
    el("p", { class: "an-label" }, el("span", { class: "an-tag" }, f.name), el("span", { class: "an-who" }, f.speaker),
      f.pos !== undefined ? el("span", { class: "an-pos" }, `${f.pos}% in`) : null),
    el("blockquote", {}, shown(f.quote)),
    el("p", {}, shown(f.why)),
    f.other_reading ? el("p", { class: "an-other" }, el("span", { class: "k" }, "Another reading: "), f.other_reading) : null,
    show ? el("button", { type: "button", class: "ghost an-show", onclick: show }, "Show in the conversation") : null);

  const draw = (r: Analysis) => {
    closePop();
    // ---- primary: the whole conversation, messenger style, a flag on every message that has findings
    const { msgs, lineMsg, speakers } = parseChat(lastText, meKey);
    const placed = r.findings.map((f) => placeFinding(f, msgs, lineMsg));
    const byMsg = new Map<number, number[]>();
    placed.forEach((m, i) => { if (m !== null) byMsg.set(m, [...(byMsg.get(m) ?? []), i]); });
    const convo = el("div", { class: "an-convo", role: "region", "aria-label": "The conversation" });
    const opens = new Map<number, () => void>();
    const bubbles: HTMLElement[] = [];
    msgs.forEach((m, k) => {
      const idx = byMsg.get(k);
      const b = el("div", { class: `bubble ${m.side}${idx ? " flagged" : ""}`, id: `msg-${k}`, "aria-label": m.speaker || "Message" },
        el("span", { class: "who" }, m.speaker || "?"), el("div", { class: "msg" }, m.text));
      if (idx) {
        const names = [...new Set(idx.map((i) => r.findings[i].name))];
        b.append(el("div", { class: "an-tags" }, ...names.map((n) => el("span", { class: "an-tag" }, n))));
        const opener = el("button", { class: "spot", type: "button", "aria-haspopup": "dialog", "aria-expanded": "false",
          "aria-label": `${plural(idx.length, "finding")} on this message` }, icon("flag"));
        const open = () => { if (!b.querySelector(".flagpop")) findingsPop(b, opener, idx.map((i) => r.findings[i]), convo); };
        opener.addEventListener("click", () => { if (b.querySelector(".flagpop")) closePop(); else open(); });
        opens.set(k, open);
        b.append(el("div", { class: "spotbox" }, opener));
      }
      bubbles.push(b);
      convo.append(b);
    });
    // "Who are you?": the page only guesses (the first speaker), and the "ai" side is drawn as the aggressor's, so the reader can say
    let who: HTMLElement | null = null;
    if (speakers.length > 1) {
      const sel = el("select", { class: "an-me", id: "an-me", "aria-label": "Which speaker is you" },
        ...speakers.map((x) => el("option", { value: x.key }, x.name)));
      const first = msgs.find((m) => m.side === "me" && m.speaker);
      sel.value = first ? speakerKey(first.speaker) : speakers[0].key;
      sel.addEventListener("change", () => {
        meKey = sel.value;
        closePop();
        parseChat(lastText, meKey).msgs.forEach((m, k) => { bubbles[k].classList.toggle("me", m.side === "me"); bubbles[k].classList.toggle("ai", m.side === "ai"); });
      });
      who = el("label", { class: "an-who-me" }, "You are ", sel);
    }
    /** Scrolls the conversation to the message a finding is on and opens its flag. Returns false if it was not placed. */
    const jump = (i: number): boolean => {
      const k = placed[i];
      if (k === null) return false;
      closePop();
      showConvo();
      document.getElementById(`msg-${k}`)?.scrollIntoView({ block: "center", behavior: "smooth" });
      opens.get(k)?.();
      return true;
    };
    const lost = r.findings.map((f, i) => ({ f, i })).filter(({ i }) => placed[i] === null);
    // ---- secondary: summary, patterns, who, timeline and every moment, behind the Summary button
    const det = el("div", { class: "an-details", role: "region", "aria-label": "Summary and findings", hidden: true });
    const sec: (Node | null)[] = [];
    const toggle = el("button", { type: "button", class: "chip an-toggle", "aria-pressed": "false" }, "Summary");
    const showConvo = () => { det.hidden = true; convo.hidden = false; toggle.textContent = "Summary"; toggle.setAttribute("aria-pressed", "false"); };
    const showDetails = () => { closePop(); convo.hidden = true; det.hidden = false; det.scrollTop = 0; toggle.textContent = "Chat"; toggle.setAttribute("aria-pressed", "true"); };
    toggle.addEventListener("click", () => { if (det.hidden) showDetails(); else showConvo(); });
    const edit = el("button", { type: "button", class: "chip an-edit", onclick: () => { closePop(); lastResult = null; showForm(); } }, "Edit");
    const bar = el("div", { class: "an-bar" }, edit, r.findings.length ? null : el("span", { class: "an-none" }, "Nothing flagged"), who, toggle);
    const finish = () => {
      if (lost.length) sec.push(el("h3", { class: "an-h" }, `Not placed (${lost.length})`), ...lost.map(({ f }) => findingCard(f)));
      det.append(...sec.filter((x): x is Node => !!x));
      body.classList.add("an-full");
      out.replaceChildren();
      body.replaceChildren(bar, convo, det);
      convo.scrollTop = 0;
    };
    if (r.summary) sec.push(el("p", { class: "an-sum" }, shown(r.summary)));
    const n = r.parts ?? 1;
    const unread = (r.read !== undefined && r.read < n ? n - r.read : 0);
    if (unread) sec.push(el("p", { class: "an-meta" }, `${plural(unread, "part")} could not be read.`));
    if (!r.findings.length) { finish(); return; }

    if (r.patterns?.length) {
      sec.push(el("h3", { class: "an-h" }, "Across the whole chat"), el("ul", { class: "an-patterns" }, ...r.patterns.map((p) => el("li", {}, shown(p)))));
    }
    if (r.by_speaker?.length) {
      sec.push(el("h3", { class: "an-h" }, "Who used what"), el("div", { class: "an-who-list" }, ...r.by_speaker.map((w) =>
        el("div", { class: "an-who-row" }, el("p", { class: "an-who-h" }, el("span", {}, w.speaker), el("span", { class: "an-who-n" }, plural(w.total, "moment"))),
          el("ul", { class: "chips" }, ...w.labels.map((l) => el("li", { class: "chip an-chip" }, `${l.name} ${l.count}`)))))));
    }
    // the timeline: one mark per finding, where it happens; a mark jumps to its card
    if (n > 1 && r.findings.some((f) => f.pos !== undefined)) {
      const strip = el("div", { class: "an-timeline", role: "group", "aria-label": "Where each moment happens, start to end" });
      r.findings.forEach((f, i) => {
        const b = el("button", { type: "button", class: "an-mark", "aria-label": `${f.name}, ${f.speaker}, ${f.pos}% in`,
          onclick: () => { if (!jump(i)) { showDetails(); showAll(); document.getElementById(`card-${i}`)?.scrollIntoView({ block: "center", behavior: "smooth" }); } } });
        b.style.setProperty("--x", `${f.pos ?? 0}%`);
        strip.append(b);
      });
      sec.push(el("h3", { class: "an-h" }, "When"), strip, el("p", { class: "an-tl-ends" }, el("span", {}, "start"), el("span", {}, "end")));
    }

    // every finding, in chat order, filterable by technique
    const labels = [...new Map(r.findings.map((f) => [f.label, f.name])).entries()]
      .map(([label, name]) => ({ label, name, n: r.findings.filter((f) => f.label === label).length })).sort((a, b) => b.n - a.n);
    let filter: string | null = null;
    let all = r.findings.length <= SHOW;
    const list = el("div", { class: "an-list" });
    const more = el("button", { type: "button", class: "ghost an-more" });
    const chipRow = el("div", { class: "chips an-filter", role: "group", "aria-label": "Show one technique" });
    const render = () => {
      const pick = r.findings.map((f, i) => ({ f, i })).filter(({ f }) => !filter || f.label === filter);
      const visible = all ? pick : pick.slice(0, SHOW);
      list.replaceChildren(...visible.map(({ f, i }) => { const c = findingCard(f, placed[i] !== null ? () => { jump(i); } : undefined); c.id = `card-${i}`; return c; }));
      more.hidden = visible.length >= pick.length;
      more.textContent = `Show all ${pick.length}`;
      chipRow.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String((b.dataset.label || null) === filter)));
    };
    const showAll = () => { filter = null; all = true; render(); };
    more.addEventListener("click", () => { all = true; render(); });
    const chip = (label: string | null, text: string) => {
      const b = el("button", { type: "button", class: "chip", "aria-pressed": "false", onclick: () => { filter = label; render(); } }, text);
      if (label) b.dataset.label = label;
      return b;
    };
    if (labels.length > 1) chipRow.append(chip(null, `All ${r.findings.length}`), ...labels.map((l) => chip(l.label, `${l.name} ${l.n}`)));
    sec.push(el("h3", { class: "an-h" }, "Every moment"), labels.length > 1 ? chipRow : null, list, more);
    render();
    finish();
  };

  const form = el("div", { class: "study-col an" }, box, el("div", { class: "an-row" }, fileBtn, file, count, go), msg, out);
  const body = shell(form);
  /** Back from the results to the box, with the text as it was. */
  const showForm = () => {
    body.classList.remove("an-full");
    body.replaceChildren(form);
    box.disabled = !!running;
    update();
    box.focus({ preventScroll: true });
  };
  update();
  if (running) void follow(running.jobId, running.parts);
  else if (lastResult) draw(lastResult);
}
