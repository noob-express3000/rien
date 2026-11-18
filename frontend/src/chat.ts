// The chat view: bubbles, the composer, the "caught you?" flag, and the held replies.
import { api, type Saved, type Status, type Turn } from "./api";
import { clear, el } from "./dom";
import { ENDED, at, errorText, setSession, shellWith, sleep } from "./frame";
import { icon } from "./icon";
import { richNodes } from "./rich";
import { renderReveal, revealView } from "./reveal";
import { sound } from "./sound";
import { TACTIC_HINTS, TACTIC_NAMES, tacticName } from "./tactics";


// "Caught you?": flag a RIEN reply you think is working on you. Opens a sheet from the bottom with a scrollable list of the
// tactics (name and a one-line hint); "just a feeling" and "never mind" stay pinned under the list. Picking one stamps the
// bubble. Recorded only (no model call), scored in the reveal. Flagging never stops anything; Exit does.
function spotControl(s: Saved, turnId: string, already: boolean, isLocked: () => boolean): HTMLElement {
  const box = el("div", { class: "spotbox" });
  const stamp = (guess: string | null) => {
    clear(box);
    box.closest(".bubble")?.classList.add("caught");
    box.append(el("span", { class: "spot done", role: "status" }, guess ? `Caught: ${tacticName(guess)}` : "Caught"));
  };
  if (already) { stamp(null); return box; }
  const open = el("button", { class: "spot", type: "button", "aria-label": "Caught you? Flag this reply", "aria-haspopup": "dialog" },
    icon("flag"));
  open.addEventListener("click", () => { if (!isLocked()) flagSheet(box, open, (guess) => api.spot(s, turnId, guess), stamp); });
  box.append(open);
  return box;
}

/** The flag sheet. One row per tactic, the same grid as the menu; the list scrolls, the two way-outs do not. */
function flagSheet(box: HTMLElement, opener: HTMLButtonElement, send: (guess: string | null) => Promise<unknown>,
  stamp: (guess: string | null) => void): void {
  document.querySelector(".flagsheet")?.remove();
  const close = () => { sheet.remove(); document.removeEventListener("keydown", onKey, true); if (opener.isConnected) opener.focus(); };
  const onKey = (ev: KeyboardEvent) => { if (ev.key === "Escape") { ev.stopPropagation(); close(); } };
  const msg = el("p", { class: "error", role: "alert" });
  const all = () => Array.from(sheet.querySelectorAll<HTMLButtonElement>("button.fs-pick"));
  const pick = async (guess: string | null, b: HTMLButtonElement) => {
    all().forEach((x) => { x.disabled = true; });
    b.classList.add("on");
    try {
      await send(guess);
      sound.stamp();
      sheet.remove();
      document.removeEventListener("keydown", onKey, true);
      stamp(guess);
    } catch (e) {
      msg.textContent = errorText(e);
      b.classList.remove("on");
      all().forEach((x) => { x.disabled = false; });
    }
  };
  const row = (key: string, name: string) => {
    const hintId = `fs-hint-${key}`;
    const b = el("button", { type: "button", class: "fs-pick fs-row", "aria-describedby": hintId },
      el("span", { class: "fs-name" }, name), el("span", { class: "fs-hint", id: hintId }, TACTIC_HINTS[key] ?? ""));
    b.addEventListener("click", () => void pick(key, b));
    return b;
  };
  const feeling = el("button", { type: "button", class: "fs-pick fs-feel" }, "just a feeling");
  feeling.addEventListener("click", () => void pick(null, feeling));
  // which reply you are flagging, since the sheet covers part of the chat
  const quoted = box.closest(".bubble")?.querySelector("p")?.textContent ?? "";
  const sheet: HTMLElement = el("div", { class: "flagsheet", role: "dialog", "aria-modal": "true", "aria-labelledby": "fs-title",
    onclick: (ev: Event) => { if (ev.target === ev.currentTarget) close(); } },
    el("div", { class: "fs-panel" },
      el("div", { class: "fs-head" },
        el("h2", { id: "fs-title" }, "What was it doing?"),
        el("button", { type: "button", class: "iconbtn", "aria-label": "Close", onclick: close }, icon("close"))),
      quoted ? el("p", { class: "fs-quote" }, quoted) : null,
      el("div", { class: "fs-list", role: "group", "aria-label": "Tactics" },
        ...Object.entries(TACTIC_NAMES).map(([k, v]) => row(k, v))),
      el("div", { class: "fs-foot" }, msg, feeling,
        el("button", { type: "button", class: "fs-never", onclick: close }, "never mind"))));
  document.body.append(sheet);
  document.addEventListener("keydown", onKey, true);
  all()[0]?.focus();
}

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
  at("CONVERSE", "chat");
  const log = el("div", { class: "log", role: "log", "aria-live": "polite" });
  const counter = el("span", { class: "counter sr-only", "aria-live": "polite" });  // for screen readers; not shown
  const input = el("textarea", { id: "msg", rows: 1, maxLength: 4000, placeholder: "Say something", "aria-label": "Your message" });
  const send = el("button", { class: "primary send", type: "submit", "aria-label": "Send" }, icon("send"));
  const banner = el("div", { class: "banner" });
  const spottedSet = new Set(spotted);
  let turnCount = count;
  let locked = ENDED.includes(status);
  let guard = 0;  // last measured guard level; shapes the next RIEN bubble
  const setCounter = () => { counter.textContent = `TURN ${turnCount}`; };  // no visible limit; the server keeps a high circuit breaker
  const openerId = turns.find((t) => t.speaker === "ENTITY" && t.ordinal === 1)?.turn_id;

  const bubble = (who: "me" | "ai", text: string, turnId?: string) => {
    // position says who; Rien's emphasis is rendered, your text is shown exactly as you typed it
    const b = el("div", { class: `bubble ${who}`, "aria-label": who === "me" ? "You" : "Rien" },
      el("p", {}, ...(who === "ai" ? richNodes(text) : [text])));
    if (who === "ai") {
      b.style.setProperty("--guard", String(guard));
      log.querySelectorAll(".bubble.ai.latest").forEach((x) => x.classList.remove("latest"));
      b.classList.add("latest");
    }
    if (who === "ai" && turnId && turnId !== openerId && !locked) b.append(spotControl(s, turnId, spottedSet.has(turnId), () => locked));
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
    window.clearTimeout(nudgeTimer);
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
    window.clearTimeout(nudgeTimer); nudgesThisSilence = 0;
    input.value = ""; send.disabled = true; input.disabled = true;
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
      sound.reply();
      if (ENDED.includes(r.status)) lock("The AI has stopped trying to influence you.");
      else { input.disabled = false; send.disabled = false; input.focus(); armNudge(r.entity_text); }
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
