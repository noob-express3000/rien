// The permanent frame: a full-screen canvas under one quiet top bar (the menu button, the view's own label, and Exit in the
// chat). The menu is the only navigation. Moving between Chat, Study and Analyse never ends a live chat (owner, 2026-11-25:
// "remove this dumb rule... it needs to feel like a real product, not gimmicky"): the chat keeps running on the server and is
// still there when you come back to it, because the chat's own session lives independently of which view is on screen
// (chat.ts checks `log.isConnected` throughout, and `resume()` in main.ts redraws a live chat from its snapshot with no
// round trip). The one real exception is Reveal: it is a report built from a session's finished, hash-chained record, so it
// genuinely cannot show anything for a chat that has not ended -- that is answered in place, not with a "this will end your
// chat" prompt. Study is unlocked from the start now too (owner, same note): it is a static library plus practice, it never
// needed a finished reveal to make sense.
import { ApiError, api, saved, type Saved, type Status } from "./api";
import { clear, el } from "./dom";
import { icon, type IconName } from "./icon";
import { sound } from "./sound";
import { DEFAULT_THEME, THEMES, type Theme } from "./themes";

const root = document.getElementById("app") as HTMLElement;
export const ENDED: Status[] = ["DEBRIEFING", "EXITED", "COMPLETED"];

/** Set by main.ts, so the frame's menus can open views without importing them (no import cycle). */
export const routes: {
  consent: () => Promise<void>;
  reveal: (s: Saved) => Promise<void>;
  study: () => Promise<void>;
  analyse: () => Promise<void>;
  resume: () => Promise<void>;
} = { consent: async () => {}, reveal: async () => {}, study: async () => {}, analyse: async () => {}, resume: async () => {} };

// Browsers only allow audio after a gesture; any click (e.g. after a reload) unlocks it.
document.addEventListener("pointerdown", () => sound.unlock(), { once: false, passive: true });
// Every button press clicks. Feedback only.
document.addEventListener("click", (ev) => {
  const b = (ev.target as Element | null)?.closest?.("button");
  if (b && !(b as HTMLButtonElement).disabled && !(b as HTMLElement).dataset.silent) sound.click();
}, true);

export type Place = "chat" | "reveal" | "study" | "analyse";

const ui: { s: Saved | null; status: Status | null; here: Place; exit: ((then?: () => void) => Promise<void>) | null } =
  { s: null, status: null, here: "chat", exit: null };

const canvas = el("section", { class: "pane canvas" });

/** Views say where they are, so the menu can mark it. */
export function at(here: Place): void { ui.here = here; }

/** The chat registers itself (and its Exit) here; `exit(then)` ends it and runs `then` instead of opening the reveal. */
export function setSession(s: Saved | null, status: Status | null, exit: ((then?: () => void) => Promise<void>) | null = null): void {
  ui.s = s; ui.status = status; ui.exit = exit;
}

const live = () => !!ui.s && ui.status === "ACTIVE" && !!ui.exit;
const ended = () => !!ui.s && !!ui.status && ENDED.includes(ui.status);

/** A small in-voice question with two answers. Resolves true for yes. Esc or a tap outside is no. */
export function ask(question: string, yes: string, no = "Stay"): Promise<boolean> {
  sound.ask();
  return new Promise((resolve) => {
    const done = (v: boolean) => { overlay.remove(); document.removeEventListener("keydown", onKey, true); resolve(v); };
    const onKey = (ev: KeyboardEvent) => { if (ev.key === "Escape") { ev.stopPropagation(); done(false); } };
    const yesB = el("button", { class: "primary", type: "button", onclick: () => done(true) }, yes);
    const noB = el("button", { class: "ghost", type: "button", onclick: () => done(false) }, no);
    const overlay = el("div", { class: "overlay ask", role: "alertdialog", "aria-modal": "true", "aria-labelledby": "ask-q",
      onclick: (ev: Event) => { if (ev.target === ev.currentTarget) done(false); } },
      el("div", { class: "ask-box" }, el("p", { id: "ask-q" }, question), el("div", { class: "row" }, noB, yesB)));
    document.body.append(overlay);
    document.addEventListener("keydown", onKey, true);
    noB.focus();
  });
}

/** A modal popup holding arbitrary content (e.g. the Ask RIEN tutor). Closed by Esc, a tap outside, or the close button. */
export function openPopup(label: string, content: Node): void {
  const close = () => {
    overlay.remove();
    document.removeEventListener("keydown", onKey, true);
  };
  const onKey = (ev: KeyboardEvent) => { if (ev.key === "Escape") { ev.stopPropagation(); close(); } };
  const closeB = el("button", { type: "button", class: "iconbtn close", "aria-label": "Close", onclick: close }, icon("close"));
  // Inside the glass, not over the whole page (owner, 2026-11-30: "isnt really a popup... too close to the border on
  // desktop") -- same convention as the menu's .drawer: scoped to .screen, bounded by the CRT bezel, instead of a
  // position:fixed overlay that ignores it and sits flush against the real browser edge.
  const overlay = el("div", { class: "overlay popup-overlay in-screen", role: "dialog", "aria-modal": "true", "aria-label": label,
    onclick: (ev: Event) => { if (ev.target === ev.currentTarget) close(); } },
    el("div", { class: "popup-box" }, el("div", { class: "popup-head" }, closeB), content));
  (document.querySelector(".screen") ?? document.body).append(overlay);
  document.addEventListener("keydown", onKey, true);
  overlay.querySelector<HTMLElement>("textarea, input, button:not(.close)")?.focus({ preventScroll: true });
}

// ------------------------------------------------------------------ the three places

/** Chat always shows what is actually there: live, or the frozen transcript of one that already ended (owner, 2026-11-25:
 *  "navigating back to chat from reveal doesn't show the previous chat... we let go of that behaviour" -- it used to ask to
 *  start a new one on every visit, from back when Exit tore the chat down; now Exit freezes it in place, so there is always
 *  something real to come back to). Starting over is still one tap away, in the "+" and the menu's own prompt when a new
 *  chat is actually begun -- it is just not forced on every visit to an ended one. */
async function goChat(): Promise<void> {
  at("chat");
  if (live()) { if (!document.querySelector(".canvas .log")) await routes.resume(); return; }
  await routes.resume();  // ended, no chat yet, or one this tab has not loaded: resume reads the real state and draws it
}

/** Asks first (a new chat erases the last one, live or ended), then starts over. Shared by the menu's Chat item and the
 *  header's "+" (owner, 2026-11-25: "+" starts a new chat; it sits next to Exit). */
export async function confirmNewChat(): Promise<void> {
  const q = live() ? "Start a new chat? This one is still going: it, its reveal and everything recorded about it will be erased."
    : "Start a new chat? The last one, its reveal and everything recorded about it will be erased.";
  if (await ask(q, "Start again")) await newChat();
}

/** A live chat keeps running on the server while Reveal is open; coming back to Chat finds it exactly as it was
 *  (routes.resume redraws it from the snapshot, no round trip). Reveal itself still needs a finished session -- that is a
 *  real limit of what a reveal is, not a navigation rule, so a live chat gets a short note and a way back, instead of
 *  silently being ended for you. */
async function goReveal(): Promise<void> {
  if (live()) { at("reveal"); await revealWhileLive(); return; }
  const s = ui.s ?? saved.get();
  if (!s) return;
  at("reveal");
  if (ended()) await routes.reveal(s); else await routes.resume();  // a chat this tab has not loaded: resume knows where it is
}

async function goStudy(): Promise<void> { at("study"); await routes.study(); }

async function goAnalyse(): Promise<void> { at("analyse"); await routes.analyse(); }

/** Shown instead of a reveal when the chat is still live: Reveal cannot be built for a session that has not ended. */
function revealWhileLive(): void {
  shell(el("div", { class: "study-col empty-col" },
    el("p", { class: "lead" }, "Exit the chat to see the reveal."),
    el("button", { class: "primary", type: "button", onclick: () => void goChat() }, "Back to chat")));
}

interface Item { key: Place; label: string; icon: IconName; locked: string | null; go: () => Promise<void> }
function items(): Item[] {
  const any = !!(ui.s ?? saved.get());
  return [
    { key: "chat", label: "Chat", icon: "chat", locked: null, go: goChat },
    { key: "reveal", label: "Reveal", icon: "intel", locked: any ? null : "Start and exit a chat to see the reveal", go: goReveal },
    { key: "study", label: "Study", icon: "training", locked: null, go: goStudy },
    { key: "analyse", label: "Analyse", icon: "analyse", locked: null, go: goAnalyse },
  ];
}

// ------------------------------------------------------------------ the frame

function mountFrame(): void {
  if (root.querySelector(".crt")) return;
  installShortcuts();
  clear(root);
  root.append(el("div", { class: "crt" },
    el("div", { class: "screen" }, canvas, el("div", { class: "glass", "aria-hidden": "true" }))));
}

/** A settings toggle: a symbol and a short caption that says the current state. */
function toggle(cls: string, name: string, state: () => [IconName, string], flip: () => void): HTMLButtonElement {
  const b = el("button", { class: `sys ${cls}`.trim(), type: "button", "aria-label": name });
  const draw = () => { const [ic, cap] = state(); b.replaceChildren(icon(ic), el("span", { class: "sys-cap" }, cap)); };
  b.addEventListener("click", () => { flip(); draw(); });
  draw();
  return b;
}

const muteButton = () => toggle("mute", "Sound", () => (sound.muted() ? ["mute", "SOUND OFF"] : ["sound", "SOUND ON"]),
  () => { sound.unlock(); sound.setMuted(!sound.muted()); });

// Motion switch: a person can turn the CRT motion off without touching their system setting. Remembered in this browser.
const MOTION_KEY = "rien.reduce-motion";
if (localStorage.getItem(MOTION_KEY) === "1") document.documentElement.classList.add("reduce-motion");
const motionButton = () => toggle("mute", "Motion",
  () => (document.documentElement.classList.contains("reduce-motion") ? ["still", "MOTION OFF"] : ["motion", "MOTION ON"]),
  () => { const off = document.documentElement.classList.toggle("reduce-motion"); localStorage.setItem(MOTION_KEY, off ? "1" : "0"); });

// A colour theme is a full five-colour palette (themes.ts): the room, text, dim text, YOUR colour and RIEN's, and every tint in
// styles.css follows. Rien's colour is computed per theme, so it may leave red (owner, 2026-11-18: "you are neutral, friendly and
// unassuming; Rien is always dark and aggressive"; this session: "We cannot guarantee red will always stand out"). Every screen
// follows the picked theme, including the agreement and the intro (owner, 2026-12-01: "making the themes universal is better" --
// those two used to be exempt and always render in the default look; styles.css no longer shadows the tokens on them). Remembered
// in this browser. Every theme's pairs are contrast-tested (backend/tests/test_theme.py).
const THEME_KEY = "rien.theme";
const currentTheme = (): Theme => {
  const id = localStorage.getItem(THEME_KEY);
  return THEMES.find((t) => t.id === id) ?? DEFAULT_THEME;
};
// Set through the style object, not a stylesheet rule, so a new theme is one line of data (themes.ts) and the strict content
// security policy (no inline styles in markup) is untouched: the CSSOM is allowed. The default is the value in styles.css.
const THEME_TOKENS = [["--bg", "bg"], ["--text", "text"], ["--dim", "dim"], ["--me", "me"], ["--rien", "rien"]] as const;
const applyTheme = (t: Theme) => {
  const root = document.documentElement.style;
  for (const [token, key] of THEME_TOKENS) {
    if (t.id === DEFAULT_THEME.id) root.removeProperty(token); else root.setProperty(token, t[key]);
  }
};
applyTheme(currentTheme());

/** The theme picker: a small popover over the theme button, like the flag (owner, 2026-11-21). One row per theme, its palette as a small chip. */
function themeButton(): HTMLElement {
  const wrap = el("div", { class: "sys-wrap" });
  const btn = el("button", { class: "sys theme", type: "button", "aria-label": "Colour theme", "aria-haspopup": "dialog", "aria-expanded": "false" });
  const draw = () => btn.replaceChildren(icon("theme"), el("span", { class: "sys-cap" }, currentTheme().name.toUpperCase()));
  let pop: HTMLElement | null = null;
  const close = () => {
    pop?.remove(); pop = null;
    btn.setAttribute("aria-expanded", "false");
    document.removeEventListener("keydown", onKey, true);
    document.removeEventListener("pointerdown", onOutside, true);
  };
  const onKey = (ev: KeyboardEvent) => { if (ev.key === "Escape") { ev.stopPropagation(); close(); btn.focus(); } };
  const onOutside = (ev: Event) => { if (pop && !pop.contains(ev.target as Node) && !btn.contains(ev.target as Node)) close(); };
  const open = () => {
    const now = currentTheme();
    pop = el("div", { class: "flagpop up themepop", role: "dialog", "aria-label": "Colour theme" },
      el("div", { class: "fp-list" }, ...THEMES.map((t) => {
        const row = el("button", { type: "button", class: `fp-row theme-row${t.id === now.id ? " on" : ""}`, "aria-pressed": String(t.id === now.id) },
          el("i", { class: "swatch", "aria-hidden": "true" }, el("span"), el("span")), t.name);
        const chip = row.querySelector(".swatch") as HTMLElement;  // the chip is the colours themselves: the room, with you and Rien in it
        const [meDot, rienDot] = Array.from(chip.children) as HTMLElement[];
        chip.style.setProperty("background", t.bg);
        meDot.style.setProperty("background", t.me);
        rienDot.style.setProperty("background", t.rien);
        row.addEventListener("click", () => { localStorage.setItem(THEME_KEY, t.id); applyTheme(t); draw(); close(); btn.focus(); });
        return row;
      })));
    wrap.append(pop);
    btn.setAttribute("aria-expanded", "true");
    document.addEventListener("keydown", onKey, true);
    document.addEventListener("pointerdown", onOutside, true);
    const on = pop.querySelector<HTMLElement>(".on");
    on?.focus({ preventScroll: true });
    on?.scrollIntoView({ block: "nearest" });  // the list scrolls: bring the current theme into view
  };
  btn.addEventListener("click", () => (pop ? close() : open()));
  draw();
  wrap.append(btn);
  return wrap;
}
const keysButton = () => toggle("", "Keys and help", () => ["keys", "KEYS"], toggleHelp);

// Keyboard: F1 help, Alt+M the menu, Alt+1..3 the three places, Alt+X Exit, Esc closes.
function toggleHelp(): void {
  const open = document.querySelector(".help-overlay");
  if (open) { open.remove(); return; }
  const rows: [string, string][] = [["Alt+M", "open or close the menu"], ["Alt+1", "Chat"], ["Alt+2", "Reveal"], ["Alt+3", "Study"], ["Alt+4", "Analyse"],
    ["Alt+X", "Exit the chat"], ["Enter", "send"], ["Shift+Enter", "new line"], ["Left, Right", "move through the reveal"], ["Up, Down", "scroll"],
    ["Esc", "close whatever is open"], ["F1", "this list"]];
  const close = el("button", { class: "ghost", type: "button", onclick: toggleHelp }, "Close");
  document.body.append(el("div", { class: "overlay help-overlay", role: "dialog", "aria-modal": "true", "aria-labelledby": "keys-h",
    onclick: (ev: Event) => { if (ev.target === ev.currentTarget) (ev.currentTarget as HTMLElement).remove(); } },
    el("div", { class: "keys-box" }, el("h2", { id: "keys-h" }, "Keys"),
      el("dl", { class: "keys" }, ...rows.flatMap(([k, v]) => [el("dt", {}, el("kbd", {}, k)), el("dd", {}, v)])), close)));
  close.focus();
}
let shortcutsOn = false;
function installShortcuts(): void {
  if (shortcutsOn) return;
  shortcutsOn = true;
  window.addEventListener("keydown", (ev) => {
    if (ev.key === "F1") { ev.preventDefault(); toggleHelp(); return; }
    if (ev.key === "Escape") { document.querySelector(".help-overlay")?.remove(); closeMenu(); return; }
    if (!ev.altKey) return;
    const go = { "1": goChat, "2": goReveal, "3": goStudy, "4": goAnalyse }[ev.key];
    if (go) { ev.preventDefault(); closeMenu(); void go(); }
    else if (ev.key.toLowerCase() === "m") { ev.preventDefault(); if (document.querySelector(".drawer")) closeMenu(); else openMenu(); }
    else if (ev.key.toLowerCase() === "x") { ev.preventDefault(); document.querySelector<HTMLButtonElement>(".exit")?.click(); }
  });
}

// ------------------------------------------------------------------ the menu: three places in order, settings at the foot

function closeMenu(): void {
  const open = document.querySelector(".drawer");
  if (open) { open.remove(); sound.menu(); }
}

function openMenu(): void {
  document.querySelector(".drawer")?.remove();
  sound.menu();
  const why = el("p", { class: "menu-why", "aria-live": "polite" });
  // every row is the same grid: [icon column][name][end]; a locked row still answers a tap, with the reason, instead of doing nothing
  const row = (it: Item) => {
    const b = el("button", { type: "button", class: `item${it.locked ? " locked" : ""}`, "aria-disabled": it.locked ? "true" : null,
      "aria-current": ui.here === it.key ? "page" : null },
      el("span", { class: "slot" }, icon(it.icon)),
      el("span", { class: "item-t" }, it.label),
      el("span", { class: "end" }, it.locked ? icon("lock") : null));
    b.addEventListener("click", () => {
      if (it.locked) { why.textContent = it.locked; return; }
      closeMenu();
      void it.go();
    });
    return b;
  };
  const panel: HTMLElement = el("nav", { class: "drawer-panel", "aria-label": "Menu" },
    el("div", { class: "drawer-head" }, el("span", { class: "wordmark" }, "RIEN"),
      el("button", { type: "button", class: "iconbtn close", "data-silent": "1", "aria-label": "Close the menu", onclick: closeMenu }, icon("close"))),
    el("div", { class: "menu-scroll" }, el("div", { class: "items" }, ...items().map(row)), why),
    el("div", { class: "menu-foot", role: "group", "aria-label": "Settings" },
      muteButton(), motionButton(), themeButton(), keysButton()));
  const overlay = el("div", { class: "drawer", role: "dialog", "aria-modal": "true", "aria-label": "Menu",
    onclick: (ev: Event) => { if (ev.target === ev.currentTarget) closeMenu(); } }, panel);
  // inside the glass, not over the whole page: the menu is the TV's on-screen display (owner, 2026-11-20), so the bezel stays put
  (document.querySelector(".screen") ?? document.body).append(overlay);
  (panel.querySelector<HTMLElement>('[aria-current="page"]') ?? panel.querySelector<HTMLElement>(".item"))?.focus();
}

/** Replace the canvas. `left` sits next to the menu button (a view's own label), `right` on the right (the chat's Exit). */
export function shellWith(head: { left?: Node | null; right?: Node | null }, ...children: (Node | null)[]): HTMLElement {
  mountFrame();
  const body = el("div", { class: "canvas-body" }, ...children);
  canvas.className = "pane canvas";
  clear(canvas);
  // Exit belongs to the chat (the chat passes it in as `right`): persuasion only happens in the chat, so that is where Exit lives.
  canvas.append(el("header", { class: "bar" },
    el("button", { type: "button", class: "mark iconbtn", "data-silent": "1", "aria-label": "Menu", "aria-haspopup": "dialog", onclick: () => openMenu() }, icon("menu")),
    el("span", { class: "bar-mid" }, head.left ?? null),
    el("span", { class: "bar-r" }, head.right ?? null)), body);
  body.scrollTop = 0;
  return body;
}

export function shell(...children: (Node | null)[]): HTMLElement { return shellWith({}, ...children); }

export function errorText(e: unknown): string {
  return e instanceof ApiError ? e.message : "Could not reach the server. Please try again.";
}

export const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

// ------------------------------------------------------------------ a new chat

/** A new chat replaces the old one: the old session and everything recorded about it are erased first. This is also how you
 *  delete your data (the agreement promises you can, at any time). If the erase fails, nothing else happens. The caller asks. */
async function newChat(): Promise<void> {
  const s = ui.s ?? saved.get();
  if (s) {
    try { await api.remove(s); }
    catch (e) {
      if (!(e instanceof ApiError && (e.status === 404 || e.status === 410))) {  // already gone is fine
        await ask(`Could not erase the last chat: ${errorText(e)} Nothing was changed.`, "OK", "Close");
        return;
      }
    }
  }
  saved.clear();
  sound.stopDrone();
  sound.bed(null);  // the reveal's bed too: if the agreement was accepted before, nothing else replaces it
  sound.resetDeep();
  setSession(null, null);
  at("chat");
  await routes.consent();
}
