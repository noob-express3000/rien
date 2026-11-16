// The permanent frame: one top bar (the RIEN mark opens the drawer, the case name, Exit) and a full-screen canvas.
// Everything else lives in the drawer, in collapsible groups.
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

type Menu = "CHAT" | "ARCADE" | "QUIZ" | "INTEL";
interface Item { label: string; note: string; run?: () => void }

const ui: { s: Saved | null; status: Status | null; menu: Menu; exit: (() => void) | null } =
  { s: null, status: null, menu: "CHAT", exit: null };

const canvas = el("section", { class: "pane canvas" });

const GAMES = [["rps", "RPS", "Beat it to the line."], ["poker", "POKER", "One draw. Keep what you trust."],
  ["maze", "MAZE", "Find the way out."], ["trail", "TRAIL", "Keep your feet."]] as const;

/** Every chat gets a case name, from its id, so you always know which one you are in. */
export function caseName(s: Saved | null = ui.s): string {
  return s ? `CASE ${s.id.replace(/-/g, "").slice(0, 4).toUpperCase()}` : "NO CASE";
}
const live = () => !!ui.s && ui.status === "ACTIVE";

function programItems(m: Exclude<Menu, "CHAT">): Item[] {
  const s = ui.s;
  const ended = !!ui.status && ENDED.includes(ui.status);
  switch (m) {
    case "ARCADE": return GAMES.map(([g, label, note]) => ({ label, note, run: () => void routes.game(g) }));
    case "QUIZ": return [
      { label: "CHAT QUIZ", note: "Rien writes one. Name the tactic.", run: () => void routes.quiz("chat") },
      { label: "CARDS", note: "Name it. Call it fair or foul.", run: () => void routes.quiz("cards") },
      { label: "STUDY", note: "How each technique works, and where it comes from.", run: () => void routes.quiz("study") }];
    case "INTEL": {
      const go = (anchor: string) => (s && ended ? () => void routes.reveal(s, anchor) : undefined);
      const note = (n: string) => (s && ended ? n : "Opens when the chat is over.");
      return [{ label: "DEBRIEF", note: note("What it did to you."), run: go("") },
        { label: "REPLAY", note: note("The chat again, with its notes."), run: go("rewind") },
        { label: "MEASURE", note: note("Where you moved, and when."), run: go("graph") },
        { label: "LOGS", note: note("Everything it wrote down."), run: go("logs") }];
    }
  }
}

const TITLES: Record<Exclude<Menu, "CHAT">, string> = { ARCADE: "ARCADE", QUIZ: "TRAINING", INTEL: "INTEL" };

/** A program's home: its options as tiles. Used by "back" buttons and Alt+2..4. */
export function openHome(m: Exclude<Menu, "CHAT">): void {
  ui.menu = m;
  shellWith({ left: el("span", { class: "title" }, TITLES[m]) },
    el("div", { class: "picker" }, ...programItems(m).map((it) => {
      const b = el("button", { type: "button", class: "pick", disabled: !it.run },
        el("span", { class: "pick-t" }, it.label), el("span", { class: "pick-n" }, it.note));
      if (it.run) b.addEventListener("click", it.run);
      return b;
    })));
}

function selectMenu(m: Menu): void {
  if (m === "CHAT") {
    ui.menu = m;
    if (!document.querySelector(".canvas .log")) void routes.resume();  // back from a program: restore the chat
  } else openHome(m);
}

export function setSession(s: Saved | null, status: Status | null, exit: (() => void) | null = null): void {
  ui.s = s; ui.status = status; ui.exit = exit;
  document.querySelectorAll(".case").forEach((n) => { n.replaceChildren(...caseParts()); });
}
const caseState = () => (!ui.s ? "IDLE" : live() ? "ACTIVE" : "CLOSED");
/** "CASE 7F3A · ACTIVE"; the status word is its own span so a narrow top bar can drop it. */
const caseParts = () => [document.createTextNode(caseName()), el("span", { class: "case-st" }, ` · ${caseState()}`)];

function mountFrame(): void {
  if (root.querySelector(".crt")) return;
  installShortcuts();
  clear(root);
  root.append(el("div", { class: "crt" },
    el("div", { class: "screen" }, canvas, el("div", { class: "glass", "aria-hidden": "true" }))));
}

function muteButton(): HTMLButtonElement {
  const b = el("button", { class: "mute item", type: "button", "aria-pressed": String(sound.muted()) });
  const label = () => { b.textContent = sound.muted() ? "SOUND OFF" : "SOUND ON"; b.setAttribute("aria-pressed", String(sound.muted())); };
  b.addEventListener("click", () => { sound.unlock(); sound.setMuted(!sound.muted()); label(); });
  label();
  return b;
}

// Motion switch: a person can turn the CRT motion off without touching their system setting. Remembered in this browser.
const MOTION_KEY = "rien.reduce-motion";
if (localStorage.getItem(MOTION_KEY) === "1") document.documentElement.classList.add("reduce-motion");
function motionButton(): HTMLButtonElement {
  const b = el("button", { class: "mute item", type: "button" });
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
  const rows = [["F1", "this help"], ["Alt+M", "the drawer"], ["Alt+1 .. Alt+4", "CHAT, ARCADE, TRAINING, INTEL"], ["Alt+X", "Exit"], ["Esc", "close this"],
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
    if (ev.key === "Escape") { document.querySelector(".help-overlay")?.remove(); closeDrawer(); return; }
    if (!ev.altKey) return;
    const n = Number(ev.key);
    if (n >= 1 && n <= 4) { ev.preventDefault(); selectMenu(MENUS[n - 1]); }
    else if (ev.key.toLowerCase() === "m") { ev.preventDefault(); if (document.querySelector(".drawer")) closeDrawer(); else openDrawer(); }
    else if (ev.key.toLowerCase() === "x") { ev.preventDefault(); document.querySelector<HTMLButtonElement>(".exit")?.click(); }
  });
}

// ------------------------------------------------------------------ the drawer: everything, grouped, collapsible

function closeDrawer(): void { document.querySelector(".drawer")?.remove(); }

function openDrawer(): void {
  closeDrawer();
  const go = (run: () => void) => () => { closeDrawer(); run(); };
  const item = (label: string, note: string, run?: () => void, cls = "") => {
    const b = el("button", { type: "button", class: `item ${cls}`.trim(), disabled: !run },
      el("span", { class: "item-t" }, label), note ? el("span", { class: "item-n" }, note) : null);
    if (run) b.addEventListener("click", go(run));
    return b;
  };
  const group = (title: string, open: boolean, ...items: HTMLElement[]) =>
    el("details", { class: "group", open }, el("summary", {}, title), el("div", { class: "items" }, ...items));
  const fromPrograms = (m: Exclude<Menu, "CHAT">) => programItems(m).map((it) => item(it.label, it.note, it.run));

  const panel = el("nav", { class: "drawer-panel", "aria-label": "Everything" },
    el("div", { class: "drawer-head" },
      el("span", { class: "mark-big" }, "RIEN"),
      el("button", { type: "button", class: "ghost small", onclick: closeDrawer, "aria-label": "Close the drawer" }, "CLOSE")),
    el("p", { class: "case" }, ...caseParts()),
    group("CONVERSE", ui.menu === "CHAT",
      item("CHAT", ui.s ? "Back to the conversation." : "Start one.", () => selectMenu("CHAT")),
      item("NEW CHAT", ui.s ? "Erases this one, and everything recorded about it." : "Sign, then begin.", () => void newChat())),
    group("ARCADE", ui.menu === "ARCADE", ...fromPrograms("ARCADE")),
    group("TRAINING", ui.menu === "QUIZ", ...fromPrograms("QUIZ")),
    group("INTEL", ui.menu === "INTEL", ...fromPrograms("INTEL")),
    group("SYSTEM", false, muteButton(), motionButton(), item("KEYS AND HELP", "", toggleHelp)));
  const overlay = el("div", { class: "drawer", role: "dialog", "aria-modal": "true", "aria-label": "The drawer",
    onclick: (ev: Event) => { if (ev.target === ev.currentTarget) closeDrawer(); } }, panel);
  document.body.append(overlay);
  (panel.querySelector("summary") as HTMLElement | null)?.focus();
}

/** Replace the canvas. `left` goes in the middle of the top bar (the case line if omitted), `right` on the right (Exit by default). */
export function shellWith(head: { left?: Node | null; right?: Node | null }, ...children: (Node | null)[]): HTMLElement {
  mountFrame();
  const body = el("div", { class: "canvas-body" }, ...children);
  clear(canvas);
  // Exit is on screen whenever a chat is live, in every view, not only in the chat
  const right = head.right ?? (live() && ui.exit ? el("button", { class: "exit", type: "button", onclick: () => { const x = ui.exit; if (x) x(); } }, "Exit") : null);
  canvas.append(el("header", { class: "bar" },
    el("button", { type: "button", class: "mark", "aria-label": "Open the drawer", "aria-haspopup": "dialog", onclick: openDrawer }, "RIEN"),
    el("span", { class: "bar-mid" }, el("span", { class: "case" }, ...caseParts()), head.left ?? null),
    el("span", { class: "bar-r" }, right)), body);
  body.scrollTop = 0;
  return body;
}

export function shell(...children: (Node | null)[]): HTMLElement { return shellWith({}, ...children); }

export function errorText(e: unknown): string {
  return e instanceof ApiError ? e.message : "Could not reach the server. Please try again.";
}

export const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

// ------------------------------------------------------------------ chat menu actions

/** New chat replaces the old one: the old session and everything recorded about it are erased first. This is also how you
 *  delete your data (the agreement promises you can, at any time). If the erase fails, nothing else happens. */
export async function newChat(): Promise<void> {
  const s = ui.s;
  if (s) {
    if (!confirm(`Start a new chat? ${caseName(s)}, and everything recorded about it, will be erased.`)) return;
    try { await api.remove(s); }
    catch (e) {
      if (!(e instanceof ApiError && (e.status === 404 || e.status === 410))) {  // already gone is fine
        alert(`Could not erase ${caseName(s)}: ${errorText(e)} Nothing was changed. Try again.`);
        return;
      }
    }
  }
  saved.clear();
  sound.stopDrone();
  setSession(null, null);
  ui.menu = "CHAT";
  void routes.consent();
}
