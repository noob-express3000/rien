// The chat view: bubbles, the composer, the "caught you?" flag, and the held replies.
import { api, type Saved, type Status, type Turn } from "./api";
import { clear, el } from "./dom";
import { ENDED, at, errorText, setSession, shellWith, sleep } from "./frame";
import { icon } from "./icon";
import { richNodes } from "./rich";
import { renderReveal, revealView } from "./reveal";
import { sound } from "./sound";
import { TACTIC_NAMES, tacticName } from "./tactics";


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
  const open = el("button", { class: "spot", type: "button", "aria-label": "Caught you? Flag this reply" }, icon("flag"));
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
