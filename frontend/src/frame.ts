// The permanent frame: a full-screen canvas under one quiet top bar (the menu button, the view's own label, and Exit in the
// chat). The menu is the only navigation: every place in the app is one item in it, so no view carries its own back button.
import { api, ApiError, saved, type Saved, type Status } from "./api";
import { clear, el } from "./dom";
import { icon, type IconName } from "./icon";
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
  games: () => ReadonlyArray<{ id: string; title: string }>;
  /** A game's level badge for the menu ("L2", "5/5"), or "" for a game without levels. */
  badge: (id: string) => string;
  /** True once the maze is cleared: unlocks the colour themes. */
  unlocked: () => boolean;
} = { consent: async () => {}, reveal: async () => {}, quiz: async () => {}, resume: async () => {}, game: async () => {},
  games: () => [], badge: () => "", unlocked: () => false };

// Browsers only allow audio after a gesture; any click (e.g. after a reload) unlocks it.
document.addEventListener("pointerdown", () => sound.unlock(), { once: false, passive: true });
// Every button press clicks. Feedback only.
document.addEventListener("click", (ev) => {
  const b = (ev.target as Element | null)?.closest?.("button");
  if (b && !(b as HTMLButtonElement).disabled) sound.click();
}, true);

type Group = "CONVERSE" | "ARCADE" | "TRAINING" | "INTEL";
const GROUP_ICON: Record<Group, IconName> = { CONVERSE: "chat", ARCADE: "arcade", TRAINING: "training", INTEL: "intel" };
/** A menu row. `icon` sits in the row's icon column (left empty when there is none, so every name starts at the same edge);
 *  `locked` shows a lock at the end of the row. No notes under names: they made the rows uneven. */
interface Item { key: string; label: string; icon?: IconName; locked?: boolean; badge?: string; run?: () => void }
/** Menu names in sentence case ("Rock paper scissors"); views keep their own headings. */
const sentence = (s: string) => s.charAt(0).toUpperCase() + s.slice(1).toLowerCase();

const ui: { s: Saved | null; status: Status | null; group: Group; here: string; exit: (() => void) | null } =
  { s: null, status: null, group: "CONVERSE", here: "chat", exit: null };

const canvas = el("section", { class: "pane canvas" });

/** Views say where they are, so the menu can mark it and open on the right group. */
export function at(group: Group, here: string): void { ui.group = group; ui.here = here; }

function items(g: Group): Item[] {
  const s = ui.s;
  const ended = !!ui.status && ENDED.includes(ui.status);
  switch (g) {
    case "CONVERSE": return [
      { key: "chat", label: "Chat", icon: "chat", run: openChat },
      { key: "new", label: "New chat", icon: "plus", run: () => void newChat() }];  // its confirm says what it erases
    case "ARCADE": return [  // one flat list: every game
      ...routes.games().map((game) => ({ key: `game:${game.id}`, label: sentence(game.title), badge: routes.badge(game.id), run: () => void routes.game(game.id) }))];
    case "TRAINING": return [
      { key: "quiz:chat", label: "Chat quiz", run: () => void routes.quiz("chat") },
      { key: "quiz:cards", label: "Cards", run: () => void routes.quiz("cards") },
      { key: "quiz:study", label: "Study", run: () => void routes.quiz("study") }];
    case "INTEL": {  // opens after a chat has ended
      const go = (anchor: string) => (s && ended ? () => void routes.reveal(s, anchor) : undefined);
      const locked = !(s && ended);
      return [{ key: "intel:", label: "Debrief", locked, run: go("") }, { key: "intel:rewind", label: "Replay", locked, run: go("rewind") },
        { key: "intel:graph", label: "Measure", locked, run: go("graph") }, { key: "intel:logs", label: "Logs", locked, run: go("logs") }];
    }
  }
}

function openChat(): void {
  at("CONVERSE", "chat");
  if (!document.querySelector(".canvas .log")) void routes.resume();  // from anywhere else: restore the chat
}

/** Nothing on screen yet (for example "Arcade only"): the wordmark, with the menu open over it. */
export function homeView(group: Group = "ARCADE"): void {
  shell(el("div", { class: "home" }, el("p", { class: "home-mark" }, "RIEN")));
  openMenu(group);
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

// Colour themes, unlocked by clearing the maze. Remembered in this browser. Contrast is tested like the default theme.
const THEMES = ["green", "ice", "white"] as const;  // your phosphor; Rien stays amber
const THEME_KEY = "rien.theme";
const currentTheme = () => localStorage.getItem(THEME_KEY) ?? "green";
const applyTheme = (name: string) => {
  THEMES.forEach((t) => document.documentElement.classList.toggle(`theme-${t}`, t === name && t !== "green"));
};
applyTheme(currentTheme());
const themeButton = () => toggle("theme", "Colour theme", () => ["theme", currentTheme().toUpperCase()], () => {
  const next = THEMES[(THEMES.indexOf(currentTheme() as typeof THEMES[number]) + 1) % THEMES.length];
  localStorage.setItem(THEME_KEY, next); applyTheme(next);
});
const keysButton = () => toggle("", "Keys and help", () => ["keys", "KEYS"], toggleHelp);

// Keyboard: F1 help, Alt+M the menu, Alt+1 the chat, Alt+2..4 the menu on ARCADE, TRAINING or INTEL, Alt+X Exit, Esc closes.
const JUMP: Group[] = ["CONVERSE", "ARCADE", "TRAINING", "INTEL"];
function toggleHelp(): void {
  const open = document.querySelector(".help-overlay");
  if (open) { open.remove(); return; }
  const rows = [["F1", "this help"], ["Alt+M", "the menu"], ["Alt+1", "the chat"], ["Alt+2 .. Alt+4", "ARCADE, TRAINING, INTEL"],
    ["Alt+X", "Exit"], ["Esc", "close this"], ["Enter / Shift+Enter", "send / new line"]];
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
    if (ev.key === "Escape") { document.querySelector(".help-overlay")?.remove(); closeMenu(); return; }
    if (!ev.altKey) return;
    const n = Number(ev.key);
    if (n === 1) { ev.preventDefault(); closeMenu(); openChat(); }
    else if (n >= 2 && n <= 4) { ev.preventDefault(); openMenu(JUMP[n - 1]); }
    else if (ev.key.toLowerCase() === "m") { ev.preventDefault(); if (document.querySelector(".drawer")) closeMenu(); else openMenu(); }
    else if (ev.key.toLowerCase() === "x") { ev.preventDefault(); document.querySelector<HTMLButtonElement>(".exit")?.click(); }
  });
}

// ------------------------------------------------------------------ the menu: every place in the app, in five groups

function closeMenu(): void { document.querySelector(".drawer")?.remove(); }

/** Open the menu, with one group open (the one you are in, unless told otherwise). Only one group is open at a time. */
export function openMenu(open: Group = ui.group): void {
  closeMenu();
  const choose = (g: Group, it: Item) => () => { closeMenu(); at(g, it.key); it.run?.(); };
  // every row is the same grid: [icon column][name][end], so all names start at one edge and every row is one height
  const row = (g: Group, it: Item) => {
    const b = el("button", { type: "button", class: `item${g === "ARCADE" && !it.icon ? " game" : ""}`, disabled: !it.run,
      "aria-current": ui.here === it.key ? "page" : null },
      el("span", { class: "slot" }, it.icon ? icon(it.icon) : null),
      el("span", { class: "item-t" }, it.label),
      el("span", { class: "end" }, it.locked ? icon("lock") : it.badge ? el("span", { class: "badge", "aria-label": `level ${it.badge}` }, it.badge) : null));
    if (it.run) b.addEventListener("click", choose(g, it));
    return b;
  };
  const group = (g: Group) => {
    const summary = el("summary", {}, el("span", { class: "slot" }, icon(GROUP_ICON[g])), el("span", { class: "g-name" }, g),
      el("span", { class: "end" }, icon("chevron", "g-chev")));
    const d = el("details", { class: "group", open: g === open, "data-group": g }, summary,
      el("div", { class: "items" }, ...items(g).map((it) => row(g, it))));
    // an accordion: opening one closes the others, so the menu stays short. On the tap itself, not on the "toggle" event: that
    // event also fires (late) for the group the menu opens with, and would close a group opened just after.
    summary.addEventListener("click", () => {
      if (!d.open) panel.querySelectorAll("details.group").forEach((o) => { if (o !== d) (o as HTMLDetailsElement).open = false; });
    });
    return d;
  };
  // the settings sit pinned at the bottom, always in reach; only the middle scrolls when the arcade list is open
  const panel: HTMLElement = el("nav", { class: "drawer-panel", "aria-label": "Menu" },
    el("div", { class: "drawer-head" }, el("span", { class: "wordmark" }, "RIEN"),
      el("button", { type: "button", class: "iconbtn close", "aria-label": "Close the menu", onclick: closeMenu }, icon("close"))),
    el("div", { class: "menu-scroll" }, group("CONVERSE"), group("ARCADE"), group("TRAINING"), group("INTEL")),
    el("div", { class: "menu-foot", role: "group", "aria-label": "Settings" },
      muteButton(), motionButton(), ...(routes.unlocked() ? [themeButton()] : []), keysButton()));
  const overlay = el("div", { class: "drawer", role: "dialog", "aria-modal": "true", "aria-label": "Menu",
    onclick: (ev: Event) => { if (ev.target === ev.currentTarget) closeMenu(); } }, panel);
  document.body.append(overlay);
  (panel.querySelector(`details[data-group="${open}"] summary`) as HTMLElement | null)?.focus();
  panel.querySelector('[aria-current="page"]')?.scrollIntoView({ block: "nearest" });
}

/** Replace the canvas. `left` sits next to the menu button (a view's own label), `right` on the right (the chat's Exit). */
export function shellWith(head: { left?: Node | null; right?: Node | null }, ...children: (Node | null)[]): HTMLElement {
  mountFrame();
  const body = el("div", { class: "canvas-body" }, ...children);
  canvas.className = "pane canvas";  // a full-bleed view (the maze) sets its own class; the next view starts clean
  clear(canvas);
  // Exit belongs to the chat (the chat passes it in as `right`). Shown in other views it read as "leave this screen" and ended
  // the chat by surprise (owner: "game opens Intel"); persuasion only happens in the chat, so that is where Exit lives.
  const right = head.right ?? null;
  canvas.append(el("header", { class: "bar" },
    el("button", { type: "button", class: "mark iconbtn", "aria-label": "Menu", "aria-haspopup": "dialog", onclick: () => openMenu() }, icon("menu")),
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
  at("CONVERSE", "chat");
  void routes.consent();
}
