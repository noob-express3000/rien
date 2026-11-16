// The permanent CRT frame: options pane, secondary options pane and the canvas every view draws into.
import { api, ApiError, saved, type Saved, type Status } from "./api";
import { clear, el } from "./dom";
import { sound } from "./sound";

const root = document.getElementById("app") as HTMLElement;
export const ENDED: Status[] = ["DEBRIEFING", "EXITED", "COMPLETED"];

/** Set by main.ts, so the frame's menus can open views without importing them (no import cycle). */
export const routes: {
  consent: () => Promise<void>;
  reveal: (s: Saved, anchor?: string) => Promise<void>;
  quiz: (mode: "study" | "cards" | "chat") => Promise<void>;
  resume: () => Promise<void>;
  game: (game: "rps" | "poker" | "maze" | "trail") => Promise<void>;
} = { consent: async () => {}, reveal: async () => {}, quiz: async () => {}, resume: async () => {}, game: async () => {} };

// Browsers only allow audio after a gesture; any click (e.g. after a reload) unlocks it.
document.addEventListener("pointerdown", () => sound.unlock(), { once: false, passive: true });
// Every button press clicks. Feedback only.
document.addEventListener("click", (ev) => {
  const b = (ev.target as Element | null)?.closest?.("button");
  if (b && !(b as HTMLButtonElement).disabled) sound.click();
}, true);

// CRT frame (permanent): a program rail (a tab bar on phones) and the canvas. A program's own options live in a picker on
// the canvas, and the small settings live behind one menu button, so the screen holds only what you need right now.

type Menu = "CHAT" | "ARCADE" | "QUIZ" | "INTEL";
interface Item { label: string; note: string; run?: () => void }

const ui: { s: Saved | null; status: Status | null; menu: Menu; exit: (() => void) | null } =
  { s: null, status: null, menu: "CHAT", exit: null };

const optsPane = el("nav", { class: "pane opts", "aria-label": "Programs" });
const canvas = el("section", { class: "pane canvas" });

const GAMES = [["rps", "RPS", "Beat it to the line."], ["poker", "POKER", "One draw. Keep what you trust."],
  ["maze", "MAZE", "Find the way out."], ["trail", "TRAIL", "Keep your feet."]] as const;

function programItems(m: Exclude<Menu, "CHAT">): Item[] {
  const s = ui.s;
  const ended = !!ui.status && ENDED.includes(ui.status);
  switch (m) {
    case "ARCADE": return GAMES.map(([g, label, note]) => ({ label, note, run: () => void routes.game(g) }));
    case "QUIZ": return [
      { label: "CHAT", note: "Rien writes one. Name the tactic.", run: () => void routes.quiz("chat") },
      { label: "CARDS", note: "Name it. Call it fair or foul.", run: () => void routes.quiz("cards") },
      { label: "STUDY", note: "How each technique works, and where it comes from.", run: () => void routes.quiz("study") }];
    case "INTEL": {
      const go = (anchor: string) => (s && ended ? () => void routes.reveal(s, anchor) : undefined);
      const note = (n: string) => (s && ended ? n : "Opens when the chat is over.");
      return [{ label: "LOGS", note: note("Everything it wrote down."), run: go("logs") },
        { label: "DEBRIEF", note: note("What it did to you."), run: go("") },
        { label: "REPLAY", note: note("The chat again, with its notes."), run: go("rewind") },
        { label: "MEASURE", note: note("Where you moved, and when."), run: go("graph") }];
    }
  }
}

/** A program's home: its options as big, readable cards. Replaces the old second button pane. */
export function openHome(m: Exclude<Menu, "CHAT">): void {
  ui.menu = m; renderMenus();
  shellWith({ left: el("span", { class: "title" }, m) },
    el("div", { class: "picker" }, ...programItems(m).map((it) => {
      const b = el("button", { type: "button", class: "pick", disabled: !it.run },
        el("span", { class: "pick-t" }, it.label), el("span", { class: "pick-n" }, it.note));
      if (it.run) b.addEventListener("click", it.run);
      return b;
    })));
}

function selectMenu(m: Menu): void {
  if (m === "CHAT") {
    ui.menu = m; renderMenus();
    if (!document.querySelector(".canvas .log")) void routes.resume();  // back from a program: restore the chat
  } else openHome(m);
}

function renderMenus(): void {
  clear(optsPane);
  (["CHAT", "ARCADE", "QUIZ", "INTEL"] as Menu[]).forEach((m) => {
    const b = el("button", { type: "button", class: `opt${ui.menu === m ? " on" : ""}`, "aria-pressed": String(ui.menu === m) }, m);
    b.addEventListener("click", () => selectMenu(m));
    optsPane.append(b);
  });
}

export function setSession(s: Saved | null, status: Status | null, exit: (() => void) | null = null): void {
  ui.s = s; ui.status = status; ui.exit = exit;
  renderMenus();
}

function mountFrame(): void {
  if (root.querySelector(".crt")) return;
  installShortcuts();
  clear(root);
  root.append(el("div", { class: "crt" },
    el("div", { class: "screen" }, el("div", { class: "side" }, optsPane), canvas,
      el("div", { class: "glass", "aria-hidden": "true" }))));
  renderMenus();
}

function muteButton(): HTMLButtonElement {
  const b = el("button", { class: "mute menu-item", type: "button", "aria-pressed": String(sound.muted()) });
  const label = () => { b.textContent = sound.muted() ? "SOUND OFF" : "SOUND ON"; b.setAttribute("aria-pressed", String(sound.muted())); };
  b.addEventListener("click", () => { sound.unlock(); sound.setMuted(!sound.muted()); label(); });
  label();
  return b;
}

// Motion switch: a person can turn the CRT motion off without touching their system setting. Remembered in this browser.
const MOTION_KEY = "rien.reduce-motion";
if (localStorage.getItem(MOTION_KEY) === "1") document.documentElement.classList.add("reduce-motion");
function motionButton(): HTMLButtonElement {
  const b = el("button", { class: "mute menu-item", type: "button" });
  const label = () => {
    const off = document.documentElement.classList.contains("reduce-motion");
    b.textContent = off ? "MOTION OFF" : "MOTION ON"; b.setAttribute("aria-pressed", String(off));
  };
  b.addEventListener("click", () => {
    const off = document.documentElement.classList.toggle("reduce-motion");
    localStorage.setItem(MOTION_KEY, off ? "1" : "0"); label();
  });
  label();
  return b;
}

// Keyboard: F1 help, Alt+1..4 switch the program menu, Alt+X Exit (the button is always there too), Esc closes help.
const MENUS: Menu[] = ["CHAT", "ARCADE", "QUIZ", "INTEL"];
function toggleHelp(): void {
  const open = document.querySelector(".help-overlay");
  if (open) { open.remove(); return; }
  const rows = [["F1", "this help"], ["Alt+1 .. Alt+4", "CHAT, ARCADE, QUIZ, INTEL"], ["Alt+X", "Exit"], ["Esc", "close this"],
    ["Enter / Shift+Enter", "send / new line"]];
  document.body.append(el("div", { class: "overlay help-overlay", role: "dialog", "aria-label": "Keyboard help",
    onclick: (ev: Event) => { if (ev.target === ev.currentTarget) (ev.currentTarget as HTMLElement).remove(); } },
    el("div", { class: "eula" }, el("h2", {}, "Keys"), ...rows.map(([k, v]) => el("p", {}, el("b", {}, k), `  ${v}`)),
      el("button", { class: "ghost", type: "button", onclick: toggleHelp }, "Close"))));
}
let shortcutsOn = false;
function installShortcuts(): void {
  if (shortcutsOn) return;
  shortcutsOn = true;
  window.addEventListener("keydown", (ev) => {
    if (ev.key === "F1") { ev.preventDefault(); toggleHelp(); return; }
    if (ev.key === "Escape") { document.querySelector(".help-overlay")?.remove(); return; }
    if (!ev.altKey) return;
    const n = Number(ev.key);
    if (n >= 1 && n <= 4) { ev.preventDefault(); selectMenu(MENUS[n - 1]); }
    else if (ev.key.toLowerCase() === "x") { ev.preventDefault(); document.querySelector<HTMLButtonElement>(".exit")?.click(); }
  });
}

/** One small button holds the settings and the rarely used chat actions; Exit stays out on the bar, always. */
function menuButton(): HTMLElement {
  const wrap = el("div", { class: "menu" });
  const btn = el("button", { class: "menu-btn", type: "button", "aria-haspopup": "true", "aria-expanded": "false", "aria-label": "Menu" }, "MENU");
  const pop = el("div", { class: "menu-pop", role: "menu", hidden: true });
  const away = (ev: Event) => { if (!wrap.contains(ev.target as Node)) close(); };
  const close = () => { pop.hidden = true; btn.setAttribute("aria-expanded", "false"); document.removeEventListener("pointerdown", away, true); };
  const item = (label: string, run: () => void, cls = "") => {
    const b = el("button", { class: `menu-item ${cls}`.trim(), type: "button", role: "menuitem" }, label);
    b.addEventListener("click", () => { close(); run(); });
    return b;
  };
  btn.addEventListener("click", () => {
    if (!pop.hidden) { close(); return; }
    clear(pop);
    pop.append(muteButton(), motionButton(), el("hr", {}), item("New chat", () => void newChat()));
    if (ui.s) pop.append(item("Delete my data", () => void deleteData(), "danger"));
    pop.append(item("Keys and help", toggleHelp));
    pop.hidden = false; btn.setAttribute("aria-expanded", "true");
    document.addEventListener("pointerdown", away, true);
  });
  wrap.append(btn, pop);
  return wrap;
}

/** Replace the canvas. `left` and `right` go in the canvas header next to the sound toggle and clock. */
export function shellWith(head: { left?: Node | null; right?: Node | null }, ...children: (Node | null)[]): HTMLElement {
  mountFrame();
  const body = el("div", { class: "canvas-body" }, ...children);
  clear(canvas);
  canvas.append(el("header", { class: "bar" }, head.left ?? el("span", {}), el("span", { class: "bar-r" }, head.right ?? null, menuButton())), body);
  body.scrollTop = 0;
  return body;
}

export function shell(...children: (Node | null)[]): HTMLElement { return shellWith({}, ...children); }

export function errorText(e: unknown): string {
  return e instanceof ApiError ? e.message : "Could not reach the server. Please try again.";
}

export const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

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
  void routes.consent();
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
