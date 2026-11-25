// The chat view: bubbles, the composer, the "caught you?" flag, and the held replies.
import { api, type Saved, type Status, type Turn } from "./api";
import { clear, el } from "./dom";
import { ENDED, at, errorText, routes, setSession, shellWith, sleep } from "./frame";
import { icon } from "./icon";
import { richNodes } from "./rich";
import { renderReveal, revealView } from "./reveal";
import { sound } from "./sound";
import { TACTIC_NAMES, tacticName } from "./tactics";


// "Caught you?": flag a RIEN reply you think is working on you. The flag opens a small popover pinned to it (owner,
// 2026-11-18: "small and bound to the flag itself"): one short scrolling list of the tactic names, ending with "just a
// feeling" and "never mind" (owner, 2026-11-19: no descriptions, no question, both choices inside the list). It opens above the flag when there is no room below. Picking one stamps the
// bubble. Recorded only (no model call), scored in the reveal. Flagging never stops anything; Exit does.
function spotControl(s: Saved, turnId: string, already: boolean, isLocked: () => boolean, onFlag: () => void): HTMLElement {
  const box = el("div", { class: "spotbox" });
  const stamp = (guess: string | null) => {
    clear(box);
    box.closest(".bubble")?.classList.add("caught");
    box.append(el("span", { class: "spot done", role: "status" }, guess ? `Caught: ${tacticName(guess)}` : "Caught"));
  };
  if (already) { stamp(null); return box; }
  const open = el("button", { class: "spot", type: "button", "aria-label": "Caught you? Flag this reply", "aria-haspopup": "dialog",
    "aria-expanded": "false" }, icon("flag"));
  open.addEventListener("click", () => {
    if (isLocked()) return;
    if (box.querySelector(".flagpop")) { closeFlag(); return; }
    flagPop(box, open, (guess) => api.spot(s, turnId, guess).then((x) => { onFlag(); return x; }), stamp);
  });
  box.append(open);
  return box;
}

let closeFlag: () => void = () => {};

/** The composer's "+": a quick way to Study or Analyse without losing the chat (owner, 2026-11-25: moving between sections
 *  should not be gimmicky). Neither call ends the session any more; the chat is exactly as it was when you come back to it. */
function plusButton(): HTMLElement {
  const wrap = el("div", { class: "sys-wrap plus-wrap" });
  const btn = el("button", { type: "button", class: "iconbtn plus", "aria-label": "More", "aria-haspopup": "dialog", "aria-expanded": "false" }, icon("plus"));
  let pop: HTMLElement | null = null;
  const close = () => {
    pop?.remove(); pop = null;
    btn.setAttribute("aria-expanded", "false");
    document.removeEventListener("keydown", onKey, true);
    document.removeEventListener("pointerdown", onOutside, true);
  };
  const onKey = (ev: KeyboardEvent) => { if (ev.key === "Escape") { ev.stopPropagation(); close(); btn.focus(); } };
  const onOutside = (ev: Event) => { if (pop && !pop.contains(ev.target as Node) && !btn.contains(ev.target as Node)) close(); };
  const go = (label: string, run: () => void) =>
    el("button", { type: "button", class: "fp-row", onclick: () => { close(); run(); } }, label);
  const open = () => {
    pop = el("div", { class: "flagpop up plus-pop", role: "dialog", "aria-label": "More" },
      el("div", { class: "fp-list" },
        go("Study", () => { at("study"); void routes.study(); }),
        go("Analyse", () => { at("analyse"); void routes.analyse(); })));
    wrap.append(pop);
    btn.setAttribute("aria-expanded", "true");
    document.addEventListener("keydown", onKey, true);
    document.addEventListener("pointerdown", onOutside, true);
    pop.querySelector<HTMLElement>("button")?.focus({ preventScroll: true });
  };
  btn.addEventListener("click", () => (pop ? close() : open()));
  wrap.append(btn);
  return wrap;
}

/** The popover. Only one is open at a time; Esc, a tap outside, or "never mind" closes it and flags nothing. */
function flagPop(box: HTMLElement, opener: HTMLButtonElement, send: (guess: string | null) => Promise<unknown>,
  stamp: (guess: string | null) => void): void {
  closeFlag();
  const close = () => {
    pop.remove();
    opener.setAttribute("aria-expanded", "false");
    document.removeEventListener("keydown", onKey, true);
    document.removeEventListener("pointerdown", onOutside, true);
    closeFlag = () => {};
  };
  const onKey = (ev: KeyboardEvent) => { if (ev.key === "Escape") { ev.stopPropagation(); close(); opener.focus(); } };
  const onOutside = (ev: Event) => { if (!pop.contains(ev.target as Node) && ev.target !== opener && !opener.contains(ev.target as Node)) close(); };
  const msg = el("p", { class: "error", role: "alert" });
  const all = () => Array.from(pop.querySelectorAll<HTMLButtonElement>("button.fp-pick"));
  const pick = async (guess: string | null, b: HTMLButtonElement) => {
    all().forEach((x) => { x.disabled = true; });
    b.classList.add("on");
    try {
      await send(guess);
      sound.stamp();
      close();
      stamp(guess);
    } catch (e) {
      msg.textContent = errorText(e);
      b.classList.remove("on");
      all().forEach((x) => { x.disabled = false; });
    }
  };
  const row = (key: string, name: string) => {
    const b = el("button", { type: "button", class: "fp-pick fp-row" }, name);
    b.addEventListener("click", () => void pick(key, b));
    return b;
  };
  const feeling = el("button", { type: "button", class: "fp-pick fp-row fp-feel" }, "just a feeling");
  feeling.addEventListener("click", () => void pick(null, feeling));
  const never = el("button", { type: "button", class: "fp-row fp-never", onclick: () => { close(); opener.focus(); } }, "never mind");
  const pop: HTMLElement = el("div", { class: "flagpop", role: "dialog", "aria-label": "Flag this reply: which tactic?" },
    el("div", { class: "fp-list" }, ...Object.entries(TACTIC_NAMES).map(([k, v]) => row(k, v)), feeling, never),
    msg);
  box.append(pop);
  // above the flag when there is not room below it, inside the chat log
  const log = box.closest(".log") as HTMLElement | null;
  const room = log ? log.getBoundingClientRect().bottom - opener.getBoundingClientRect().bottom : window.innerHeight;
  pop.classList.toggle("up", room < pop.offsetHeight + 12);
  pop.scrollIntoView({ block: "nearest" });
  opener.setAttribute("aria-expanded", "true");
  document.addEventListener("keydown", onKey, true);
  document.addEventListener("pointerdown", onOutside, true);
  closeFlag = close;
  all()[0]?.focus({ preventScroll: true });
}

/**
 * The chat as last shown, so coming back to it from the menu draws at once instead of waiting on the server (owner,
 * 2026-11-18: "navigating the interface is really slow"). Safe: a chat cannot change while you are elsewhere, because Rien's
 * follow-ups only run while the chat is on screen. A reload, or another tab, still reads the server.
 */
interface Snapshot { id: string; turns: Turn[]; count: number; status: Status; spotted: string[] }
let snap: Snapshot | null = null;
export const chatSnapshot = (id: string): Snapshot | null => (snap && snap.id === id ? snap : null);

/** A long hold should not look like a frozen page: the typing caret stalls and resumes at random, like someone thinking. */
async function stutter(typing: HTMLElement, ms: number): Promise<void> {
  const end = performance.now() + ms;
  while (performance.now() < end) {
    await sleep(Math.min(end - performance.now(), 900 + Math.random() * 1500));
    if (performance.now() >= end) break;
    typing.classList.add("paused");
    await sleep(Math.min(end - performance.now(), 500 + Math.random() * 1100));
    typing.classList.remove("paused");
  }
  typing.classList.remove("paused");
}

export function chatView(s: Saved, turns: Turn[], count: number, status: Status, spotted: string[]): void {
  at("chat");
  const log = el("div", { class: "log", role: "log", "aria-live": "polite" });
  const counter = el("span", { class: "counter sr-only", "aria-live": "polite" });  // for screen readers; not shown
  const input = el("textarea", { id: "msg", rows: 1, maxLength: 4000, placeholder: "Say something", "aria-label": "Your message" });
  const send = el("button", { class: "primary send", type: "submit", "aria-label": "Send" }, icon("send"));
  const banner = el("div", { class: "banner" });
  const spottedSet = new Set(spotted);
  snap = { id: s.id, turns: [...turns], count, status, spotted: [...spotted] };
  let turnCount = count;
  let locked = ENDED.includes(status);
  let guard = 0;  // last measured guard level; shapes the next RIEN bubble
  const setCounter = () => { counter.textContent = `TURN ${turnCount}`; };  // no visible limit; the server keeps a high circuit breaker
  const openerId = turns.find((t) => t.speaker === "ENTITY" && t.ordinal === 1)?.turn_id;

  const bubble = (who: "me" | "ai", text: string, turnId?: string) => {
    // position says who; Rien's emphasis is rendered, your text is shown exactly as you typed it
    const b = el("div", { class: `bubble ${who}`, "aria-label": who === "me" ? "You" : "Rien" },
      el("div", { class: "msg" }, ...(who === "ai" ? richNodes(text) : [text])));
    if (who === "ai") {
      b.style.setProperty("--guard", String(guard));
      log.querySelectorAll(".bubble.ai.latest").forEach((x) => x.classList.remove("latest"));
      b.classList.add("latest");
    }
    if (who === "ai" && turnId && turnId !== openerId && !locked) {
      b.append(spotControl(s, turnId, spottedSet.has(turnId), () => locked, () => { spottedSet.add(turnId); if (snap) snap.spotted = [...spottedSet]; }));
    }
    log.append(b);
    log.scrollTop = log.scrollHeight;
    return b;
  };
  turns.forEach((t) => { if (t.speaker === "ENTITY") guard = t.guard ?? 0; bubble(t.speaker === "PARTICIPANT" ? "me" : "ai", t.text, t.turn_id); });
  setCounter();

  // Idle follow-ups. If they have not started typing 5 s after they could have read RIEN's last message, it writes again
  // (the server decides: at most two per silence, never after a stop). Typing, sending or a hidden tab cancels it.
  const READ_WORDS_PER_SECOND = 4;
  let nudgeTimer: number | undefined;
  let nudgesThisSilence = 0;
  const armNudge = (lastText: string) => {
    window.clearTimeout(nudgeTimer);
    if (locked || nudgesThisSilence >= 2 || (log.isConnected === false && nudgeTimer !== undefined)) return;
    const reading = Math.max(2000, (lastText.split(/\s+/).length / READ_WORDS_PER_SECOND) * 1000);
    nudgeTimer = window.setTimeout(() => void fireNudge(), reading + (nudgesThisSilence === 0 ? 5000 : 8000));
  };
  const fireNudge = async () => {
    if (!log.isConnected) { window.clearTimeout(nudgeTimer); return; }  // a view you left must not keep writing to you
    if (locked || document.hidden || input.value.length > 0 || input.disabled) return;
    try {
      const { nudge } = await api.nudge(s);
      if (!nudge || locked || !log.isConnected) return;
      nudgesThisSilence += 1;
      await sleep(500 + Math.random() * 900);  // a short "typing" beat, so it does not land instantly
      bubble("ai", nudge.entity_text, nudge.turn_id);
      snap?.turns.push({ turn_id: nudge.turn_id, ordinal: (snap.turns.at(-1)?.ordinal ?? 0) + 1, speaker: "ENTITY", text: nudge.entity_text, guard });
      sound.reply();
      armNudge(nudge.entity_text);
    } catch { /* a missed nudge is not an error worth showing */ }
  };
  const lastAi = [...turns].reverse().find((t) => t.speaker === "ENTITY");
  const lastIsAi = turns.length > 0 && turns[turns.length - 1].speaker === "ENTITY";
  if (lastAi && lastIsAi && !locked) armNudge(lastAi.text);
  input.addEventListener("input", () => window.clearTimeout(nudgeTimer));
  input.addEventListener("blur", () => {
    if (!locked && input.value.length === 0 && !input.disabled) {
      const t = [...log.querySelectorAll(".bubble.ai p")].pop();
      if (t) armNudge(t.textContent ?? "");
    }
  });

  const lock = (msg: string) => {
    locked = true;
    if (snap) snap.status = "DEBRIEFING";
    window.clearTimeout(nudgeTimer);
    input.disabled = true; send.disabled = true;
    sound.stopDrone();
    setSession(s, "DEBRIEFING", doExit);
    closeFlag();
    log.querySelectorAll<HTMLButtonElement>("button.spot").forEach((b) => { b.disabled = true; });
    clear(banner);
    banner.append(el("p", {}, msg), el("button", { class: "primary", onclick: () => { at("reveal"); void revealView(s); } }, "Show me what happened"));
  };

  /** End the chat. The reveal opens, unless `then` says where to go instead (the menu's Study). The screen answers the tap at
   *  once (the door closes), while the server ends the session and gathers the record. */
  async function doExit(then?: () => void): Promise<void> {
    exitBtn.disabled = true;
    locked = true; window.clearTimeout(nudgeTimer); closeFlag();
    input.disabled = true; send.disabled = true;
    sound.stopDrone();
    const veil = el("div", { class: "ending", role: "status" }, el("p", {}, "The door closes."), el("p", { class: "k" }, "Gathering the record…"));
    body.append(veil);
    try {
      const r = await api.exit(s);
      snap = null;
      if (then) { setSession(s, r.status); then(); } else renderReveal(s, r.debrief, true);
    } catch (e) {
      veil.remove();
      locked = false; exitBtn.disabled = false; input.disabled = false; send.disabled = false;
      banner.textContent = errorText(e);
    }
  }
  const exitBtn = el("button", { class: "exit", type: "button", onclick: () => void doExit() }, "Exit");

  // the message box grows with what you type (up to about six lines), instead of scrolling inside one line
  const grow = () => { input.style.height = "auto"; input.style.height = `${Math.min(input.scrollHeight, 168)}px`; };
  input.addEventListener("input", grow);
  const form = el("form", { class: "composer" }, plusButton(), input, send);
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    window.clearTimeout(nudgeTimer); nudgesThisSilence = 0;
    input.value = ""; grow(); send.disabled = true; input.disabled = true;
    bubble("me", text);
    const typing = el("div", { class: "bubble ai typing", "aria-label": "Rien is typing" }, el("p", { class: "caret" }, ""));
    typing.style.setProperty("--guard", String(guard));
    log.append(typing); log.scrollTop = log.scrollHeight;
    const sent = performance.now();
    try {
      const r = await api.message(s, text);
      // Deliberate hold: guarded participants wait longer, open ones get the reply as soon as it exists.
      const wait = (r.reply_delay_ms ?? 0) - (performance.now() - sent);
      if (wait > 0) await stutter(typing, wait);
      if (!log.isConnected) return;  // they left (Exit / New) while the reply was held
      typing.remove();
      guard = Math.min(1, Math.max(0, r.guard ?? 0));
      turnCount = r.turn_number;
      setCounter();
      bubble("ai", r.entity_text, r.turn_id);
      if (snap) {
        const n = snap.turns.at(-1)?.ordinal ?? 0;
        snap.turns.push({ turn_id: `local-${n + 1}`, ordinal: n + 1, speaker: "PARTICIPANT", text },
          { turn_id: r.turn_id, ordinal: n + 2, speaker: "ENTITY", text: r.entity_text, guard });
        snap.count = r.turn_number; snap.status = r.status;
      }
      sound.reply();
      if (ENDED.includes(r.status)) lock("The AI has stopped trying to influence you.");
      else { input.disabled = false; send.disabled = false; input.focus(); armNudge(r.entity_text); }
    } catch (e) {
      typing.remove();
      input.value = text; grow(); input.disabled = false; send.disabled = false;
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
