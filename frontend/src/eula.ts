// The long agreement, shown once per browser (again if the disclosure changes). Its last section is the exact text the
// server records consent against, so the participant has to scroll past the theatre to reach it. Text only, never innerHTML.
import { api } from "./api";
import { el } from "./dom";
import { openHome } from "./frame";

const KEY = "rien.eula";

function inline(text: string): Node[] {
  return text.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/).filter(Boolean).map((part) => {
    if (part.startsWith("**")) return el("strong", {}, part.slice(2, -2));
    if (part.startsWith("*")) return el("em", {}, part.slice(1, -1));
    return document.createTextNode(part);
  });
}

function render(md: string): HTMLElement[] {
  const out: HTMLElement[] = [];
  for (const block of md.split(/\n{2,}/)) {
    const t = block.trim();
    if (!t || t.startsWith("<!--")) continue;
    if (t.startsWith("# ")) out.push(el("h2", {}, t.slice(2)));
    else if (t.startsWith("## ")) out.push(el("h3", {}, t.slice(3)));
    else if (t === "---") out.push(el("hr", {}));
    else out.push(el("p", {}, ...inline(t.replace(/\n/g, " "))));
  }
  return out;
}

export function eulaAccepted(version: string): boolean { return localStorage.getItem(KEY) === version; }

/** Resolves when the agreement is signed (immediately if this browser already signed this revision). */
export async function ensureEula(force = false): Promise<void> {
  const { version, text } = await api.eula();
  if (!force && eulaAccepted(version)) return;
  await new Promise<void>((resolve) => {
    const scroller = el("div", { class: "eula-scroll", tabindex: 0 }, ...render(text));
    const boxes = ["I consent to taking part, as described in section 99.", "I am 18 or over.",
      "I understand I am talking to an AI that will profile me and may try to persuade me."].map((label, i) =>
      el("label", { class: "check" }, el("input", { type: "checkbox", id: `eula${i}` }), label));
    const agree = el("button", { class: "primary", type: "button", disabled: true }, "I AGREE");
    const refuse = el("button", { class: "ghost", type: "button" }, "I do not agree");
    // The arcade needs no agreement: the game model sees only game moves. Signing is for the chat.
    const arcade = el("button", { class: "ghost", type: "button", onclick: () => { overlay.remove(); openHome("ARCADE"); } }, "Arcade only");
    const hint = el("p", { class: "k" }, "Scroll to the bottom. The part that matters is the last section.");
    let atEnd = false;
    const sync = () => { agree.disabled = !(atEnd && boxes.every((b) => (b.querySelector("input") as HTMLInputElement).checked)); };
    scroller.addEventListener("scroll", () => {
      if (scroller.scrollTop + scroller.clientHeight >= scroller.scrollHeight - 12) { atEnd = true; hint.textContent = "Thank you for reading it."; sync(); }
    });
    boxes.forEach((b) => b.addEventListener("change", sync));
    agree.addEventListener("click", () => { localStorage.setItem(KEY, version); overlay.remove(); resolve(); });
    refuse.addEventListener("click", () => {
      overlay.replaceChildren(el("div", { class: "eula" }, el("h2", {}, "No problem."),
        el("p", {}, "Nothing was recorded. You can close this tab.")));
    });
    const overlay = el("div", { class: "overlay", role: "dialog", "aria-modal": "true", "aria-label": "User agreement" },
      el("div", { class: "eula" }, scroller, hint, ...boxes, el("div", { class: "row" }, agree, refuse, arcade)));
    document.body.append(overlay);
    scroller.focus();
  });
}
