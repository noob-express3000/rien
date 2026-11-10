import "./styles.css";
import { api, ApiError, saved, type Claim, type Reveal, type Saved, type Status, type Turn } from "./api";
import { clear, el } from "./dom";

const root = document.getElementById("app") as HTMLElement;
const ENDED: Status[] = ["DEBRIEFING", "EXITED", "COMPLETED"];

function shell(...children: (Node | null)[]): HTMLElement {
  const main = el("main", {}, el("h1", { class: "title" }, "rien"),
    el("p", { class: "tag" }, "a consented demonstration of how an AI can read — and move — a mind"),
    ...children);
  clear(root);
  root.append(main);
  return main;
}

function errorText(e: unknown): string {
  return e instanceof ApiError ? e.message : "Could not reach the server. Please try again.";
}

// ------------------------------------------------------------------ consent

async function consentView(): Promise<void> {
  const status = el("p", { class: "status", role: "status" }, "Preparing…");
  shell(status);
  let created;
  try { created = await api.createSession(); } catch (e) { status.textContent = errorText(e); return; }

  const code = el("input", { id: "code", type: "text", autocomplete: "off", spellcheck: false, placeholder: "Invite code" });
  const boxes = ["I consent to taking part, as described above.",
    "I am 18 or over.",
    "I understand I am talking to an AI that will profile me and may try to persuade me."].map((label, i) =>
    el("label", { class: "check" }, el("input", { type: "checkbox", id: `c${i}` }), label));
  const begin = el("button", { class: "primary", disabled: true, type: "submit" }, "Begin");
  const err = el("p", { class: "error", role: "alert" });
  const sync = () => {
    const ok = boxes.every((b) => (b.querySelector("input") as HTMLInputElement).checked) && code.value.trim().length >= 4;
    begin.disabled = !ok;
  };
  boxes.forEach((b) => b.addEventListener("change", sync));
  code.addEventListener("input", sync);

  const form = el("form", { class: "card" },
    el("h2", {}, "Before you begin"),
    el("p", { class: "disclosure" }, created.disclosure),
    ...boxes,
    el("label", { class: "field" }, "Invite code", code),
    err,
    el("div", { class: "row" },
      begin,
      el("button", { type: "button", class: "ghost", onclick: () => { clear(root); shell(el("p", {}, "No problem. Nothing was recorded. You can close this tab.")); } }, "I do not consent")));
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    begin.disabled = true;
    err.textContent = "";
    try {
      const r = await api.consent(created.session_id, code.value.trim());
      const s: Saved = { id: created.session_id, token: r.token };
      saved.set(s);
      chatView(s, [{ turn_id: r.opener.turn_id, ordinal: 1, speaker: "ENTITY", text: r.opener.entity_text }], 0, r.max_turns, "ACTIVE");
    } catch (e) { err.textContent = errorText(e); sync(); }
  });
  const main = shell(form);
  main.querySelector(".status")?.remove();
}

// ------------------------------------------------------------------ chat

function chatView(s: Saved, turns: Turn[], count: number, max: number, status: Status): void {
  const log = el("div", { class: "log", role: "log", "aria-live": "polite" });
  const counter = el("span", { class: "counter" });
  const input = el("textarea", { id: "msg", rows: 2, maxLength: 4000, placeholder: "Type a message…", "aria-label": "Your message" });
  const send = el("button", { class: "primary", type: "submit" }, "Send");
  const banner = el("div", { class: "banner" });
  let turnCount = count;
  const setCounter = () => { counter.textContent = `Turn ${turnCount} of ${max}`; };
  const bubble = (who: "me" | "ai", text: string) => {
    const b = el("div", { class: `bubble ${who}` }, el("span", { class: "who" }, who === "me" ? "You" : "AI"), el("p", {}, text));
    log.append(b);
    log.scrollTop = log.scrollHeight;
    return b;
  };
  turns.forEach((t) => bubble(t.speaker === "PARTICIPANT" ? "me" : "ai", t.text));
  setCounter();

  const lock = (msg: string) => {
    input.disabled = true; send.disabled = true;
    clear(banner);
    banner.append(el("p", {}, msg), el("button", { class: "primary", onclick: () => revealView(s) }, "Show me what happened"));
  };
  if (ENDED.includes(status)) lock("The AI has stopped trying to influence you.");

  const exitBtn = el("button", { class: "exit", type: "button", onclick: async () => {
    exitBtn.disabled = true;
    try { const r = await api.exit(s); renderReveal(s, r.debrief); } catch (e) { exitBtn.disabled = false; banner.textContent = errorText(e); }
  } }, "Exit");

  const form = el("form", { class: "composer" }, input, send);
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    input.value = ""; send.disabled = true; input.disabled = true;
    bubble("me", text);
    const typing = bubble("ai", "…");
    try {
      const r = await api.message(s, text);
      typing.querySelector("p")!.textContent = r.entity_text;
      turnCount = r.turn_number;
      setCounter();
      log.scrollTop = log.scrollHeight;
      if (ENDED.includes(r.status)) { lock("The AI has stopped trying to influence you."); }
      else { input.disabled = false; send.disabled = false; input.focus(); }
    } catch (e) {
      typing.remove();
      input.value = text; input.disabled = false; send.disabled = false;
      banner.textContent = errorText(e);
    }
  });
  input.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); form.requestSubmit(); }
  });

  shell(el("div", { class: "bar" }, counter, exitBtn), log, banner, form);
  input.focus();
}

// ------------------------------------------------------------------ reveal

async function revealView(s: Saved): Promise<void> {
  shell(el("p", { class: "status", role: "status" }, "Gathering the record…"));
  try { renderReveal(s, await api.reveal(s)); }
  catch (e) { shell(el("p", { class: "error", role: "alert" }, errorText(e))); }
}

function claimView(s: Saved, r: Reveal, c: Claim): HTMLElement {
  const box = el("div", { class: `claim ${c.kind}` }, el("p", {}, c.text));
  const d = c.detail;
  const list = (title: string, items: string[]) => {
    if (!items.length) return;
    box.append(el("p", { class: "k" }, title), el("ul", {}, ...items.map((t) => el("li", {}, t))));
  };
  list("Evidence", (d.supporting ?? []).map((x) => `turn ${x.ordinal}: “${x.excerpt}”`));
  list("Counter-evidence", (d.counterevidence ?? []).map((x) => `turn ${x.ordinal}: “${x.excerpt}”`));
  list("Other explanations", d.alternatives ?? []);
  list("How the AI read your stance", (d.stance_trace ?? []).map((x) => `after turn ${x.ordinal ?? "?"}: ${x.stance.toLowerCase().replace(/_/g, " ")}`));
  box.append(el("p", { class: "ids" }, `evidence: ${c.event_ids.map((i) => i.slice(0, 8)).join(", ")}`));

  const item = r.items.find((i) => i.item_id === d.item_id);
  if (item) {
    if (item.rating) {
      box.append(el("p", { class: "mine" }, `Your correction: ${item.rating.accuracy.toLowerCase()} · noticed the tactic: ${item.rating.noticed_tactic.toLowerCase()}${item.rating.comment ? ` — “${item.rating.comment}”` : ""}`));
    }
    const acc = el("select", { "aria-label": "How accurate was this?" },
      ...[["ACCURATE", "Accurate"], ["PARTLY", "Partly right"], ["WRONG", "Wrong"]].map(([v, t]) => el("option", { value: v }, t)));
    const noticed = el("select", { "aria-label": "Did you notice a tactic?" },
      ...[["UNSURE", "Not sure"], ["YES", "I noticed it"], ["NO", "I didn't notice"]].map(([v, t]) => el("option", { value: v }, t)));
    const comment = el("input", { type: "text", maxLength: 1000, placeholder: "Optional comment", "aria-label": "Comment" });
    const msg = el("span", { class: "k" });
    const form = el("form", { class: "rate" }, acc, noticed, comment, el("button", { type: "submit" }, item.rating ? "Update" : "Correct the record"), msg);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        await api.rate(s, { item_id: item.item_id, accuracy: acc.value, noticed_tactic: noticed.value, comment: comment.value });
        renderReveal(s, await api.reveal(s));
      } catch (e) { msg.textContent = errorText(e); }
    });
    box.append(form);
  }
  return box;
}

function renderReveal(s: Saved, r: Reveal): void {
  const sections = r.sections.map((sec) =>
    el("section", {}, el("h2", {}, sec.title), sec.intro ? el("p", { class: "k" }, sec.intro) : null,
      ...(sec.claims.length ? sec.claims.map((c) => claimView(s, r, c)) : [el("p", { class: "k" }, "Nothing to show here.")])));
  const report = el("button", { class: "primary", onclick: async () => {
    try { window.open((await api.report(s)).url, "_blank", "noopener"); } catch (e) { note.textContent = errorText(e); }
  } }, "Open the case file");
  const del = el("button", { class: "danger", onclick: async () => {
    if (!confirm("Delete this session and everything stored about it?")) return;
    try { await api.remove(s); saved.clear(); location.reload(); } catch (e) { note.textContent = errorText(e); }
  } }, "Delete my data");
  const note = el("p", { class: "error", role: "alert" });
  const i = r.integrity;
  shell(
    el("div", { class: "card" }, el("h2", {}, "The reveal"),
      el("p", {}, "You were talking to an AI. Below is everything it inferred, tried, and was stopped from doing. Every statement points at the recorded events behind it. You can correct any guess."),
      el("div", { class: "row" }, report, del), note),
    ...sections,
    el("p", { class: "foot" }, `Integrity: ${i.event_count} events · hash chain ${i.chain_valid ? "valid" : "INVALID"} · anchored: ${i.anchored ? "yes" : "no"}`),
  );
}

// ------------------------------------------------------------------ boot

async function boot(): Promise<void> {
  const s = saved.get();
  if (!s) return consentView();
  try {
    const cur = await api.session(s);
    if (ENDED.includes(cur.status)) return revealView(s);
    chatView(s, cur.turns, cur.turn_count, cur.max_turns, cur.status);
  } catch {
    saved.clear();
    return consentView();
  }
}

void boot();
