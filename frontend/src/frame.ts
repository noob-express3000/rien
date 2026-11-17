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
  game: (id: string) => Promise<void>;
  /** The arcade's games, found by arcade/index.ts; the frame only lists them. */
  games: () => ReadonlyArray<{ id: string; title: string; group: "games" | "odd" }>;
  campaign: (() => void) | null;
  /** True once the campaign is cleared: unlocks the colour themes. */
  unlocked: () => boolean;
} = { consent: async () => {}, reveal: async () => {}, quiz: async () => {}, resume: async () => {}, game: async () => {},
  games: () => [], campaign: null, unlocked: () => false };

// Browsers only allow audio after a gesture; any click (e.g. after a reload) unlocks it.
document.addEventListener("pointerdown", () => sound.unlock(), { once: false, passive: true });
// Every button press clicks. Feedback only.
document.addEventListener("click", (ev) => {
  const b = (ev.target as Element | null)?.closest?.("button");
  if (b && !(b as HTMLButtonElement).disabled) sound.click();
}, true);

type Menu = "CHAT" | "ARCADE" | "QUIZ" | "INTEL";
interface Item { label: string; note: string; run?: () => void; section?: string }

const ui: { s: Saved | null; status: Status | null; menu: Menu; exit: (() => void) | null } =
  { s: null, status: null, menu: "CHAT", exit: null };

const canvas = el("section", { class: "pane canvas" });



function programItems(m: Exclude<Menu, "CHAT">): Item[] {
  const s = ui.s;
  const ended = !!ui.status && ENDED.includes(ui.status);
  switch (m) {
    case "ARCADE": {
      const camp = routes.campaign;
      const list = (group: "games" | "odd", section: string) => routes.games().filter((g) => g.group === group)
        .map((g, i) => ({ label: g.title, note: "", section: i === 0 ? section : undefined, run: () => void routes.game(g.id) }));
      return [...(camp ? [{ label: "THE SEVEN ROOMS", note: "The campaign.", section: "CAMPAIGN", run: camp }] : []),
        ...list("games", "GAMES"), ...list("odd", "ODD ONES")];
    }
    case "QUIZ": return [
      { label: "CHAT QUIZ", note: "", run: () => void routes.quiz("chat") },
      { label: "CARDS", note: "", run: () => void routes.quiz("cards") },
      { label: "STUDY", note: "", run: () => void routes.quiz("study") }];
    case "INTEL": {
      const go = (anchor: string) => (s && ended ? () => void routes.reveal(s, anchor) : undefined);
      const note = s && ended ? "" : "LOCKED";
      return [{ label: "DEBRIEF", note, run: go("") }, { label: "REPLAY", note, run: go("rewind") },
        { label: "MEASURE", note, run: go("graph") }, { label: "LOGS", note, run: go("logs") }];
    }
  }
}

const TITLES: Record<Exclude<Menu, "CHAT">, string> = { ARCADE: "ARCADE", QUIZ: "TRAINING", INTEL: "INTEL" };

/** A program's home: its options as tiles. Used by "back" buttons and Alt+2..4. */
export function openHome(m: Exclude<Menu, "CHAT">): void {
  ui.menu = m;
  shellWith({ left: el("span", { class: "title" }, TITLES[m]) },
    el("div", { class: "picker" }, ...programItems(m).flatMap((it) => {
      const b = el("button", { type: "button", class: "pick", disabled: !it.run },
        el("span", { class: "pick-t" }, it.label), it.note ? el("span", { class: "pick-n" }, it.note) : null);
      if (it.run) b.addEventListener("click", it.run);
      return it.section ? [el("h3", { class: "pick-section" }, it.section), b] : [b];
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
}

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

// Colour themes, unlocked by clearing the seven rooms. Remembered in this browser. Contrast is tested like the default theme.
const THEMES = ["green", "amber", "ice"] as const;
const THEME_KEY = "rien.theme";
const applyTheme = (name: string) => {
  THEMES.forEach((t) => document.documentElement.classList.toggle(`theme-${t}`, t === name && t !== "green"));
};
applyTheme(localStorage.getItem(THEME_KEY) ?? "green");
function themeButton(): HTMLButtonElement {
  const b = el("button", { class: "mute item", type: "button" });
  const label = () => { b.textContent = `THEME: ${(localStorage.getItem(THEME_KEY) ?? "green").toUpperCase()}`; };
  b.addEventListener("click", () => {
    const now = THEMES.indexOf((localStorage.getItem(THEME_KEY) ?? "green") as typeof THEMES[number]);
    const next = THEMES[(now + 1) % THEMES.length];
    localStorage.setItem(THEME_KEY, next); applyTheme(next); label();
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
    group("CONVERSE", ui.menu === "CHAT",
      item("CHAT", "", () => selectMenu("CHAT")),
      item("NEW CHAT", ui.s ? "Erases this one." : "", () => void newChat())),
    // the arcade has too many games for the drawer: the drawer opens its home, where they are grouped
    group("ARCADE", ui.menu === "ARCADE",
      ...(routes.campaign ? [item("THE SEVEN ROOMS", "", routes.campaign)] : []),
      item("ALL GAMES", "", () => openHome("ARCADE"))),
    group("TRAINING", ui.menu === "QUIZ", ...fromPrograms("QUIZ")),
    group("INTEL", ui.menu === "INTEL", ...fromPrograms("INTEL")),
    group("SYSTEM", false, muteButton(), motionButton(), ...(routes.unlocked() ? [themeButton()] : []),
      item("KEYS AND HELP", "", toggleHelp)));
  const overlay = el("div", { class: "drawer", role: "dialog", "aria-modal": "true", "aria-label": "The drawer",
    onclick: (ev: Event) => { if (ev.target === ev.currentTarget) closeDrawer(); } }, panel);
  document.body.append(overlay);
  (panel.querySelector("summary") as HTMLElement | null)?.focus();
}

/** Replace the canvas. `left` goes in the middle of the top bar (the case line if omitted), `right` on the right (Exit by default). */
export function shellWith(head: { left?: Node | null; right?: Node | null }, ...children: (Node | null)[]): HTMLElement {
  mountFrame();
  const body = el("div", { class: "canvas-body" }, ...children);
  canvas.className = "pane canvas";  // a full-bleed view (the maze) sets its own class; the next view starts clean
  clear(canvas);
  // Exit belongs to the chat (the chat passes it in as `right`). Shown in other views it read as "leave this screen" and ended
  // the chat by surprise (owner: "game opens Intel"); persuasion only happens in the chat, so that is where Exit lives.
  const right = head.right ?? null;
  canvas.append(el("header", { class: "bar" },
    el("button", { type: "button", class: "mark", "aria-label": "Open the drawer", "aria-haspopup": "dialog", onclick: openDrawer }, "RIEN"),
    el("span", { class: "bar-mid" }, head.left ?? null),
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
    if (!confirm("Start a new chat? This one, and everything recorded about it, will be erased.")) return;
    try { await api.remove(s); }
    catch (e) {
      if (!(e instanceof ApiError && (e.status === 404 || e.status === 410))) {  // already gone is fine
        alert(`Could not erase this chat: ${errorText(e)} Nothing was changed. Try again.`);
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
