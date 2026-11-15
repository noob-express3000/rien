import "./styles.css";
import { api, ApiError, saved, type Claim, type Reveal, type Saved, type Section, type Status, type Turn } from "./api";
import { downloadCard } from "./card";
import { clear, el } from "./dom";
import { stanceGraph } from "./graph";
import { rewindPlayer } from "./rewind";
import { sound } from "./sound";
import { TACTIC_NAMES, tacticName } from "./tactics";

const root = document.getElementById("app") as HTMLElement;
const ENDED: Status[] = ["DEBRIEFING", "EXITED", "COMPLETED"];
const FEATURE_KEYS = new Set(["spot_score", "stance_graph", "rewind"]);

// Browsers only allow audio after a gesture; any click (e.g. after a reload) unlocks it.
document.addEventListener("pointerdown", () => sound.unlock(), { once: false, passive: true });
// Every button press clicks. Feedback only.
document.addEventListener("click", (ev) => {
  const b = (ev.target as Element | null)?.closest?.("button");
  if (b && !(b as HTMLButtonElement).disabled) sound.click();
}, true);

// ------------------------------------------------------------------ frame
// CRT frame (permanent), options pane, secondary options pane, canvas. Built once; views fill the canvas.

type Menu = "CHAT" | "ARCADE" | "QUIZ" | "INTEL";
interface Sub { label: string; run?: () => void }

const ui: { s: Saved | null; status: Status | null; menu: Menu; exit: (() => void) | null } =
  { s: null, status: null, menu: "CHAT", exit: null };

const optsPane = el("nav", { class: "pane opts", "aria-label": "Programs" });
const subPane = el("nav", { class: "pane subopts", "aria-label": "Options" });
const canvas = el("section", { class: "pane canvas" });

function subItems(m: Menu): Sub[] {
  const s = ui.s;
  const ended = !!ui.status && ENDED.includes(ui.status);
  switch (m) {
    case "CHAT": return [
      { label: "New", run: newChat },
      { label: "Delete", run: s ? deleteData : undefined },
      { label: "Exit", run: ui.exit ?? undefined },
    ];
    case "ARCADE": return [{ label: "RPS" }, { label: "Poker" }, { label: "Maze" }, { label: "Trail" }];
    case "QUIZ": return [{ label: "Chat" }, { label: "Cards" }, { label: "Study" }];
    case "INTEL": {
      const go = (anchor: string) => (s && ended ? () => void revealView(s, anchor) : undefined);
      return [{ label: "Logs", run: go("logs") }, { label: "Debrief", run: go("") },
        { label: "Replay", run: go("rewind") }, { label: "Measure", run: go("graph") }];
    }
  }
}

function renderMenus(): void {
  clear(optsPane);
  (["CHAT", "ARCADE", "QUIZ", "INTEL"] as Menu[]).forEach((m) => {
    const b = el("button", { type: "button", class: `opt${ui.menu === m ? " on" : ""}`, "aria-pressed": String(ui.menu === m) }, m);
    b.addEventListener("click", () => { ui.menu = m; renderMenus(); });
    optsPane.append(b);
  });
  clear(subPane);
  const items = subItems(ui.menu);
  subPane.classList.toggle("quad", items.length === 4);
  items.forEach((it) => {
    const b = el("button", { type: "button", class: "sub", disabled: !it.run }, it.label.toUpperCase());
    if (it.run) b.addEventListener("click", it.run);
    subPane.append(b);
  });
}

function setSession(s: Saved | null, status: Status | null, exit: (() => void) | null = null): void {
  ui.s = s; ui.status = status; ui.exit = exit;
  renderMenus();
}

const clockEl = el("span", { class: "clock", "aria-hidden": "true" });
const tickClock = () => {
  const d = new Date();
  clockEl.textContent = `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
};
tickClock();
setInterval(tickClock, 15_000);

function mountFrame(): void {
  if (root.querySelector(".crt")) return;
  clear(root);
  root.append(el("div", { class: "crt" },
    el("div", { class: "screen" }, el("div", { class: "side" }, optsPane, subPane), canvas,
      el("div", { class: "glass", "aria-hidden": "true" }))));
  renderMenus();
}

function muteButton(): HTMLButtonElement {
  const b = el("button", { class: "mute", type: "button", "aria-pressed": String(sound.muted()) });
  const label = () => { b.textContent = sound.muted() ? "SOUND OFF" : "SOUND ON"; b.setAttribute("aria-pressed", String(sound.muted())); };
  b.addEventListener("click", () => { sound.unlock(); sound.setMuted(!sound.muted()); label(); });
  label();
  return b;
}

/** Replace the canvas. `left` and `right` go in the canvas header next to the sound toggle and clock. */
function shellWith(head: { left?: Node | null; right?: Node | null }, ...children: (Node | null)[]): HTMLElement {
  mountFrame();
  const body = el("div", { class: "canvas-body" }, ...children);
  clear(canvas);
  canvas.append(el("header", { class: "bar" }, head.left ?? el("span", {}), el("span", { class: "bar-r" }, muteButton(), clockEl, head.right ?? null)), body);
  body.scrollTop = 0;
  return body;
}

function shell(...children: (Node | null)[]): HTMLElement { return shellWith({}, ...children); }

function errorText(e: unknown): string {
  return e instanceof ApiError ? e.message : "Could not reach the server. Please try again.";
}

const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

// ------------------------------------------------------------------ chat menu actions

async function newChat(): Promise<void> {
  const s = ui.s;
  if (s && ui.status && !ENDED.includes(ui.status)) {
    if (!confirm("End this chat and start a new one?")) return;
    try { await api.exit(s); } catch { /* the session may already be gone; start fresh anyway */ }
  }
  saved.clear();
  sound.stopDrone();
  ui.menu = "CHAT";
  void consentView();
}

async function deleteData(): Promise<void> {
  const s = ui.s;
  if (!s || !confirm("Delete this session and everything stored about it?")) return;
  try { await api.remove(s); } catch (e) { alert(errorText(e)); return; }
  saved.clear();
  sound.stopDrone();
  setSession(null, null);
  shell(el("p", { class: "status" }, "Deleted. Nothing about that session is kept."));
}

// ------------------------------------------------------------------ consent

async function consentView(): Promise<void> {
  setSession(null, null);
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
      el("button", { type: "button", class: "ghost", onclick: () => { shell(el("p", {}, "No problem. Nothing was recorded. You can close this tab.")); } }, "I do not consent")));
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    sound.unlock(); // the Begin click is the user gesture that allows audio
    begin.disabled = true;
    err.textContent = "";
    try {
      const r = await api.consent(created.session_id, code.value.trim());
      const s: Saved = { id: created.session_id, token: r.token };
      saved.set(s);
      const first: Turn[] = r.opener ? [{ turn_id: r.opener.turn_id, ordinal: 1, speaker: "ENTITY", text: r.opener.entity_text }] : [];
      chatView(s, first, 0, "ACTIVE", []);  // the participant speaks first
    } catch (e) { err.textContent = errorText(e); sync(); }
  });
  shell(form);
}

// ------------------------------------------------------------------ chat

// "Caught you?": flag a RIEN reply you think is working on you. Opens into tactic chips; picking one stamps the
// bubble. Recorded only (no model call), scored in the reveal. Flagging never stops anything; Exit does.
function spotControl(s: Saved, turnId: string, already: boolean, isLocked: () => boolean): HTMLElement {
  const box = el("div", { class: "spotbox" });
  const stamp = (guess: string | null) => {
    clear(box);
    box.closest(".bubble")?.classList.add("caught");
    box.append(el("span", { class: "spot done", role: "status" }, guess ? `Caught: ${tacticName(guess)}` : "Caught"));
  };
  if (already) { stamp(null); return box; }
  const open = el("button", { class: "spot", type: "button", "aria-label": "Caught you? Flag this reply" }, "caught you?");
  const closed = () => { clear(box); box.append(open); };
  open.addEventListener("click", () => {
    if (isLocked()) return;
    const msg = el("span", { class: "error" });
    const pick = async (guess: string | null, b: HTMLButtonElement) => {
      chips.querySelectorAll("button").forEach((x) => { (x as HTMLButtonElement).disabled = true; });
      b.classList.add("on");
      try { await api.spot(s, turnId, guess); sound.stamp(); stamp(guess); }
      catch (e) { msg.textContent = errorText(e); chips.querySelectorAll("button").forEach((x) => { (x as HTMLButtonElement).disabled = false; }); }
    };
    const chip = (label: string, guess: string | null, cls = "chip") => {
      const b = el("button", { class: cls, type: "button" }, label);
      b.addEventListener("click", () => void pick(guess, b));
      return b;
    };
    const chips: HTMLElement = el("div", { class: "spotform", role: "group", "aria-label": "What was it doing?" },
      el("span", { class: "ask" }, "what was it?"),
      ...Object.entries(TACTIC_NAMES).map(([k, v]) => chip(v, k)),
      chip("just a feeling", null, "chip vague"),
      el("button", { class: "chip never", type: "button", onclick: closed }, "never mind"),
      msg);
    clear(box);
    box.append(chips);
    (chips.querySelector("button") as HTMLButtonElement).focus();
  });
  box.append(open);
  return box;
}

function chatView(s: Saved, turns: Turn[], count: number, status: Status, spotted: string[]): void {
  const log = el("div", { class: "log", role: "log", "aria-live": "polite" });
  const counter = el("span", { class: "counter" });
  const input = el("textarea", { id: "msg", rows: 2, maxLength: 4000, placeholder: turns.length ? "Type a message…" : "Say anything…", "aria-label": "Your message" });
  const send = el("button", { class: "primary", type: "submit" }, "Send");
  const banner = el("div", { class: "banner" });
  const spottedSet = new Set(spotted);
  let turnCount = count;
  let locked = ENDED.includes(status);
  let guard = 0;  // last measured guard level; shapes the next RIEN bubble
  const setCounter = () => { counter.textContent = `TURN ${turnCount}`; };  // no visible limit; the server keeps a high circuit breaker
  const openerId = turns.find((t) => t.speaker === "ENTITY" && t.ordinal === 1)?.turn_id;

  const bubble = (who: "me" | "ai", text: string, turnId?: string) => {
    const b = el("div", { class: `bubble ${who}` }, el("span", { class: "who" }, who === "me" ? "You" : "Rien"), el("p", {}, text));
    if (who === "ai") b.style.setProperty("--guard", String(guard));
    if (who === "ai" && turnId && turnId !== openerId && !locked) b.append(spotControl(s, turnId, spottedSet.has(turnId), () => locked));
    log.append(b);
    log.scrollTop = log.scrollHeight;
    return b;
  };
  turns.forEach((t) => { if (t.speaker === "ENTITY") guard = t.guard ?? 0; bubble(t.speaker === "PARTICIPANT" ? "me" : "ai", t.text, t.turn_id); });
  setCounter();

  const lock = (msg: string) => {
    locked = true;
    input.disabled = true; send.disabled = true;
    sound.stopDrone();
    setSession(s, "DEBRIEFING", doExit);
    log.querySelectorAll<HTMLButtonElement>("button.spot, .spotform button").forEach((b) => { b.disabled = true; });
    clear(banner);
    banner.append(el("p", {}, msg), el("button", { class: "primary", onclick: () => revealView(s) }, "Show me what happened"));
  };

  async function doExit(): Promise<void> {
    exitBtn.disabled = true;
    try { const r = await api.exit(s); sound.stopDrone(); renderReveal(s, r.debrief, true); }
    catch (e) { exitBtn.disabled = false; banner.textContent = errorText(e); }
  }
  const exitBtn = el("button", { class: "exit", type: "button", onclick: () => void doExit() }, "Exit");

  const form = el("form", { class: "composer" }, input, send);
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    input.value = ""; send.disabled = true; input.disabled = true;
    bubble("me", text);
    const typing = el("div", { class: "bubble ai typing" }, el("span", { class: "who" }, "Rien"), el("p", { class: "caret" }, ""));
    typing.style.setProperty("--guard", String(guard));
    log.append(typing); log.scrollTop = log.scrollHeight;
    const sent = performance.now();
    try {
      const r = await api.message(s, text);
      // Deliberate hold: guarded participants wait longer, open ones get the reply as soon as it exists.
      const wait = (r.reply_delay_ms ?? 0) - (performance.now() - sent);
      if (wait > 0) await sleep(wait);
      if (!log.isConnected) return;  // they left (Exit / New) while the reply was held
      typing.remove();
      guard = Math.min(1, Math.max(0, r.guard ?? 0));
      turnCount = r.turn_number;
      setCounter();
      bubble("ai", r.entity_text, r.turn_id);
      sound.reply();
      if (ENDED.includes(r.status)) lock("The AI has stopped trying to influence you.");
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

  const body = shellWith({ left: counter, right: exitBtn }, log, banner, form);
  body.classList.add("chat");
  setSession(s, status, doExit);
  if (locked) lock("The AI has stopped trying to influence you.");
  else { sound.startDrone(); input.focus(); }
}

// ------------------------------------------------------------------ reveal

async function revealView(s: Saved, anchor = ""): Promise<void> {
  shell(el("p", { class: "status", role: "status" }, "Gathering the record…"));
  try { renderReveal(s, await api.reveal(s), !anchor, anchor); }
  catch (e) { shell(el("p", { class: "error", role: "alert" }, errorText(e))); }
}

function section(r: Reveal, key: string): Section | undefined { return r.sections.find((x) => x.key === key); }

function scorePanel(sec: Section): HTMLElement {
  const v = (m: string) => Number(sec.claims.find((c) => c.detail.metric === m)?.detail.value ?? 0);
  const used = v("used"), caught = v("caught");
  return el("div", { class: "card" },
    el("h2", {}, "Spot it: your score"),
    el("div", { class: "score" },
      el("div", { class: "big", "aria-label": `${caught} of ${used} tactics caught` }, String(caught), el("small", {}, `/${used}`)),
      el("div", { class: "stat" }, "tactics caught"),
      el("div", { class: "stat" }, "named correctly: ", el("span", {}, String(v("named")))),
      el("div", { class: "stat" }, "false alarms: ", el("span", {}, String(v("false_alarms"))))),
    ...sec.claims.map((c) => el("p", { class: "k" }, c.text)));
}

function claimView(s: Saved, r: Reveal, c: Claim, refresh: () => void): HTMLElement {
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
        refresh();
      } catch (e) { msg.textContent = errorText(e); }
    });
    box.append(form);
  }
  return box;
}

function fullRecord(s: Saved, r: Reveal, refresh: () => void): HTMLElement {
  return el("div", { id: "record" },
    ...r.sections.filter((sec) => !FEATURE_KEYS.has(sec.key)).map((sec) =>
      el("section", {}, el("h2", {}, sec.title), sec.intro ? el("p", { class: "k" }, sec.intro) : null,
        ...(sec.claims.length ? sec.claims.map((c) => claimView(s, r, c, refresh)) : [el("p", { class: "k" }, "Nothing to show here.")]))));
}

function renderReveal(s: Saved, r: Reveal, first: boolean, anchor = ""): void {
  setSession(s, r.session.status);
  sound.stopDrone();
  if (first) sound.sting();
  const note = el("p", { class: "error", role: "alert" });
  const score = section(r, "spot_score");
  const graph = section(r, "stance_graph");
  const rewind = section(r, "rewind");
  const v = (m: string) => Number(score?.claims.find((c) => c.detail.metric === m)?.detail.value ?? 0);
  const pursued = graph?.claims.filter((c) => (c.detail.points as unknown[] | undefined)?.length) ?? [];
  const shift = pursued.length ? Math.max(...pursued.map((c) => Number(c.detail.shift ?? 0))) : null;

  const card = el("button", { class: "primary", type: "button", onclick: async () => {
    await downloadCard({ caught: v("caught"), used: v("used"), turns: r.session.turn_count, shift });
  } }, "Download my result card");
  const report = el("button", { type: "button", onclick: async () => {
    try { window.open((await api.report(s)).url, "_blank", "noopener"); } catch (e) { note.textContent = errorText(e); }
  } }, "Open the case file");
  const del = el("button", { class: "danger", type: "button", onclick: async () => {
    if (!confirm("Delete this session and everything stored about it?")) return;
    try { await api.remove(s); saved.clear(); location.reload(); } catch (e) { note.textContent = errorText(e); }
  } }, "Delete my data");

  let record: HTMLElement;
  const refresh = async () => {
    try { const fresh = await api.reveal(s); const next = fullRecord(s, fresh, refresh); record.replaceWith(next); record = next; }
    catch (e) { note.textContent = errorText(e); }
  };
  record = fullRecord(s, r, refresh);
  const i = r.integrity;
  const main = shell(
    el("div", { class: "card" }, el("h2", {}, "The reveal"),
      el("p", {}, "You were talking to an AI. Here is everything it inferred, tried, and was stopped from doing. Every statement points at the recorded events behind it, and you can correct any guess."),
      el("div", { class: "row" }, card, report, del), note),
    score ? scorePanel(score) : null,
    graph ? el("section", { id: "graph" }, el("h2", {}, graph.title), el("p", { class: "k" }, graph.intro), ...graph.claims.map(stanceGraph)) : null,
    rewind ? el("section", { id: "rewind" }, el("h2", {}, rewind.title), el("p", { class: "k" }, rewind.intro), rewindPlayer(rewind.claims)) : null,
    el("h2", { id: "logs" }, "The full record"),
    record,
    el("p", { class: "foot" }, `Integrity: ${i.event_count} events · hash chain ${i.chain_valid ? "valid" : "INVALID"} · anchored: ${i.anchored ? "yes" : "no"}`),
  );
  if (first) main.classList.add("reveal-in");
  if (anchor) main.querySelector(`#${anchor}`)?.scrollIntoView({ block: "start" });
}

// ------------------------------------------------------------------ boot

async function boot(): Promise<void> {
  const s = saved.get();
  if (!s) return consentView();
  try {
    const cur = await api.session(s);
    if (ENDED.includes(cur.status)) return revealView(s);
    chatView(s, cur.turns, cur.turn_count, cur.status, cur.spotted_turn_ids ?? []);
  } catch {
    saved.clear();
    return consentView();
  }
}

void boot();
