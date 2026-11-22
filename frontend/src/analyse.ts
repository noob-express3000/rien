// ANALYSE (owner, 2026-11-21; long chats 2026-11-22): a menu place of its own. Paste a conversation from anywhere, or load a .txt
// export of up to 200,000 characters, and Rien, with its persuasion switched off, marks the lines that use a technique. Long chats
// are read in overlapping parts in the background, each part checked twice, then described as a whole; the page shows progress,
// then the summary, the patterns across the chat, who used what, a timeline and every finding. Nothing is kept: the server holds
// the result only until this page collects it. Text only, never innerHTML.
import { ApiError, api, studySession, type Analysis, type Finding } from "./api";
import { el } from "./dom";
import { at, errorText, shell, sleep } from "./frame";
import { icon } from "./icon";
import { sound } from "./sound";

const MAX = 200_000;
const PART = 8000;
const SHOW = 25;  // findings shown before "show all"
let draft = "";  // what is in the box survives moving around the menu (this tab only)
let lastResult: Analysis | null = null;
let running: { jobId: string; parts: number } | null = null;  // an analysis still running when the reader left the page
/** The server masks with {EMAIL}, {PHONE}, {NUMBER}; show them as plain words. */
const shown = (t: string): string => t.replace(/\{(EMAIL|PHONE|NUMBER)\}/g, (_, k: string) => `[${k.toLowerCase()} hidden]`);
const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : many}`;

export async function analyseView(): Promise<void> {
  at("analyse");
  const box = el("textarea", { id: "analyse-text", rows: 12, maxLength: MAX + 10_000, spellcheck: false, "aria-label": "The chat to analyse",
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
          if (out.isConnected) out.scrollIntoView({ block: "start", behavior: "smooth" });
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
      const job = await api.analyse(s, box.value);
      await follow(job.job_id, job.parts);
    } catch (e) {
      out.replaceChildren();
      msg.textContent = errorText(e);
      box.disabled = false;
      update();
    }
  });

  const findingCard = (f: Finding) => el("article", { class: "an-find" },
    el("p", { class: "an-label" }, el("span", { class: "an-tag" }, f.name), el("span", { class: "an-who" }, f.speaker),
      f.pos !== undefined ? el("span", { class: "an-pos" }, `${f.pos}% in`) : null),
    el("blockquote", {}, shown(f.quote)),
    el("p", {}, shown(f.why)),
    f.other_reading ? el("p", { class: "an-other" }, el("span", { class: "k" }, "Another reading: "), f.other_reading) : null);

  const draw = (r: Analysis) => {
    const parts: (Node | null)[] = [el("h3", { class: "an-h" }, "What it found")];
    if (r.summary) parts.push(el("p", { class: "an-sum" }, shown(r.summary)));
    const n = r.parts ?? 1;
    if (n > 1) {
      const note = `${plural(r.findings.length, "moment")} across ${plural(n, "part")}.`
        + (r.read !== undefined && r.read < n ? ` ${plural(n - r.read, "part")} could not be read.` : "")
        + (r.checked !== undefined && r.checked < (r.read ?? n) ? ` The second check ran on ${r.checked} of ${r.read ?? n}.` : "");
      parts.push(el("p", { class: "an-meta" }, note));
    }
    if (!r.findings.length) {
      parts.push(el("p", {}, "No clear technique stood out in this chat."));
      out.replaceChildren(...parts.filter((x): x is Node => !!x));
      return;
    }

    if (r.patterns?.length) {
      parts.push(el("h3", { class: "an-h" }, "Across the whole chat"), el("ul", { class: "an-patterns" }, ...r.patterns.map((p) => el("li", {}, shown(p)))));
    }
    if (r.by_speaker?.length) {
      parts.push(el("h3", { class: "an-h" }, "Who used what"), el("div", { class: "an-who-list" }, ...r.by_speaker.map((w) =>
        el("div", { class: "an-who-row" }, el("p", { class: "an-who-h" }, el("span", {}, w.speaker), el("span", { class: "an-who-n" }, plural(w.total, "moment"))),
          el("ul", { class: "chips" }, ...w.labels.map((l) => el("li", { class: "chip an-chip" }, `${l.name} ${l.count}`)))))));
    }
    // the timeline: one mark per finding, where it happens; a mark jumps to its card
    if (n > 1 && r.findings.some((f) => f.pos !== undefined)) {
      const strip = el("div", { class: "an-timeline", role: "group", "aria-label": "Where each moment happens, start to end" });
      r.findings.forEach((f, i) => {
        const b = el("button", { type: "button", class: "an-mark", "aria-label": `${f.name}, ${f.speaker}, ${f.pos}% in`,
          onclick: () => { showAll(); document.getElementById(`card-${i}`)?.scrollIntoView({ block: "center", behavior: "smooth" }); } });
        b.style.setProperty("--x", `${f.pos ?? 0}%`);
        strip.append(b);
      });
      parts.push(el("h3", { class: "an-h" }, "When"), strip, el("p", { class: "an-tl-ends" }, el("span", {}, "start"), el("span", {}, "end")));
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
      list.replaceChildren(...visible.map(({ f, i }) => { const c = findingCard(f); c.id = `card-${i}`; return c; }));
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
    parts.push(el("h3", { class: "an-h" }, "Every moment"), labels.length > 1 ? chipRow : null, list, more);
    render();
    out.replaceChildren(...parts.filter((x): x is Node => !!x));
  };

  shell(el("div", { class: "study-col an" },
    el("h2", { class: "view-h" }, "Analyse"),
    el("p", { class: "lead" }, "Paste a conversation from anywhere, or load a .txt export of up to 200,000 characters, and Rien will "
      + "mark where persuasion techniques were used. Long chats take a minute or so."),
    box,
    el("div", { class: "an-row" }, fileBtn, file, count, go),
    el("p", { class: "an-note" }, icon("lock"),
      "It is analysed and then discarded: nothing is kept. Email addresses and phone numbers are masked, and names are hidden "
      + "from the AI. It includes the other person's messages, so only use chats you are part of."),
    msg, out));
  update();
  if (running) void follow(running.jobId, running.parts);
  else if (lastResult) draw(lastResult);
}
