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
} = { consent: async () => {}, reveal: async () => {} };

// Browsers only allow audio after a gesture; any click (e.g. after a reload) unlocks it.
document.addEventListener("pointerdown", () => sound.unlock(), { once: false, passive: true });
// Every button press clicks. Feedback only.
document.addEventListener("click", (ev) => {
  const b = (ev.target as Element | null)?.closest?.("button");
  if (b && !(b as HTMLButtonElement).disabled) sound.click();
}, true);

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
      const go = (anchor: string) => (s && ended ? () => void routes.reveal(s, anchor) : undefined);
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

export function setSession(s: Saved | null, status: Status | null, exit: (() => void) | null = null): void {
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
export function shellWith(head: { left?: Node | null; right?: Node | null }, ...children: (Node | null)[]): HTMLElement {
  mountFrame();
  const body = el("div", { class: "canvas-body" }, ...children);
  clear(canvas);
  canvas.append(el("header", { class: "bar" }, head.left ?? el("span", {}), el("span", { class: "bar-r" }, muteButton(), clockEl, head.right ?? null)), body);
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
