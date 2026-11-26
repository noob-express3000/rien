// One fixed-corner trigger, shared by every place that needs a control within thumb reach while a long page scrolls
// (owner, 2026-11-26: "something like flag... spawning from an icon located to the far left or far right near a bottom
// corner... Otherwise navigation just sucks"). Used by Study ("Ask RIEN about this") and Replay (play / step / skip).
//
// The trigger is position: fixed, so it stays put however far the page or stage scrolls. It sits at the bottom RIGHT by
// default: that is where the thumb rests for most people, and it matches the flag icon at the bottom right of a chat bubble.
// A use can ask for the left instead. It sits above the reveal's page arrows (--corner-bottom), so it never covers them.
//
// Two modes. Give it a `panel` and it toggles a small flag-style popover pinned above it (Esc, a tap outside or the close
// button closes it, focus goes back to the trigger). Give it `onOpen` instead and it only launches something else, such as
// the modal openPopup() in frame.ts, which brings its own closing behaviour.
import { el } from "./dom";
import { icon, type IconName } from "./icon";

export type CornerSide = "left" | "right";

export interface CornerOptions {
  label: string;
  icon: IconName;
  side?: CornerSide;  // default "right"
  panel?: Node;
  onOpen?: () => void;
  modal?: boolean;  // onOpen opens a dialog (sets aria-haspopup="dialog" on the trigger)
}

export interface Corner {
  root: HTMLElement;
  button: HTMLButtonElement;
  close: () => void;
  setIcon: (name: IconName) => void;
}

let uid = 0;

export function cornerTrigger(o: CornerOptions): Corner {
  const side: CornerSide = o.side ?? "right";
  const button = el("button", { type: "button", class: "corner-btn", "aria-label": o.label, "aria-haspopup": "dialog" }, icon(o.icon));
  const root = el("div", { class: `corner corner-${side}` }, button);
  let pop: HTMLElement | null = null;

  const setIcon = (name: IconName) => button.replaceChildren(icon(name));

  const close = () => {
    if (!pop) return;
    pop.hidden = true;
    button.setAttribute("aria-expanded", "false");
    document.removeEventListener("keydown", onKey, true);
    document.removeEventListener("pointerdown", onOutside, true);
  };
  const onKey = (ev: KeyboardEvent) => {
    if (!root.isConnected) { close(); return; }  // the view changed under an open panel
    if (ev.key === "Escape") { ev.stopPropagation(); close(); button.focus(); }
  };
  const onOutside = (ev: Event) => {
    if (!root.isConnected || !root.contains(ev.target as Node)) close();
  };

  if (o.panel) {
    const id = `corner-pop-${++uid}`;
    const closeB = el("button", { type: "button", class: "iconbtn corner-close", "aria-label": `Close ${o.label}`,
      onclick: () => { close(); button.focus(); } }, icon("close"));
    pop = el("div", { class: "flagpop corner-pop", id, role: "dialog", "aria-label": o.label, hidden: true },
      el("div", { class: "corner-pop-head" }, closeB), o.panel);
    root.append(pop);
    button.setAttribute("aria-controls", id);
    button.setAttribute("aria-expanded", "false");
    button.addEventListener("click", () => {
      if (!pop) return;
      if (!pop.hidden) { close(); return; }
      pop.hidden = false;
      button.setAttribute("aria-expanded", "true");
      document.addEventListener("keydown", onKey, true);
      document.addEventListener("pointerdown", onOutside, true);
      pop.querySelector<HTMLElement>("button:not(:disabled):not(.corner-close)")?.focus({ preventScroll: true });
    });
  } else {
    if (!o.modal) button.removeAttribute("aria-haspopup");
    button.addEventListener("click", () => o.onOpen?.());
  }
  return { root, button, close, setIcon };
}
