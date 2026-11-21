// The long agreement, shown once per browser (again if the disclosure changes). Its last section is the exact text the
// server records consent against, so the participant has to scroll past the theatre to reach it. Full screen, no frame, large
// text from the top edge; the checkbox and the button stay hidden until the end is reached (owner, 2026-11-18: "more
// immersive"). A keyboard user can skip straight to the literal part, the text that is recorded. Text only, never innerHTML.
import { ApiError, api, invite } from "./api";
import { el } from "./dom";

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

function eulaAccepted(version: string): boolean { return localStorage.getItem(KEY) === version; }

/** Resolves when the agreement is signed and, where the server asks for one, a valid invite code is entered (immediately if this
 *  browser already did both for this revision). The code opens everything: the chat, Study and Analyse. */
export async function ensureEula(): Promise<void> {
  const { version, text, invite_required: needCode } = await api.eula();
  if (eulaAccepted(version) && (!needCode || invite.get())) return;
  await new Promise<void>((resolve) => {
    const body = render(text);
    const real = body.find((n) => n.tagName === "H3" && /WHAT ACTUALLY HAPPENS/.test(n.textContent ?? ""));  // the recorded text
    if (real) real.id = "eula-terms";
    // One box for the three things the server records (consent, adult, understood the AI's role); all stay explicit.
    const box = el("input", { type: "checkbox", id: "eula-ok" });
    const ok = el("label", { class: "check" }, box,
      "I am 18 or over, I understand this AI will profile me and try to persuade me, and I agree to what actually happens.");
    const agree = el("button", { class: "primary", type: "button", disabled: true }, "I AGREE");
    const code = el("input", { id: "code", type: "text", autocomplete: "off", spellcheck: false, placeholder: "RIEN-XXXX-XXXX",
      "aria-describedby": "code-note" });
    code.value = invite.get();
    const err = el("p", { class: "error", role: "alert" });
    const codeBox = needCode ? el("div", { class: "eula-code" },
      el("label", { for: "code" }, "Invite code"), code,
      el("p", { class: "eula-code-note", id: "code-note" }, "Each code has a daily limit on chats, analyses and tutor questions."),
      err) : null;
    const end = el("div", { class: "eula-end", hidden: true }, ok, codeBox, el("div", { class: "row" }, agree));
    const sentinel = el("div", { class: "eula-sentinel", "aria-hidden": "true" });
    const skip = el("a", { class: "skip", href: "#eula-terms" }, "Skip to what actually happens");
    const scroller = el("div", { class: "eula-scroll", tabindex: 0, "aria-label": "User agreement" }, skip, ...body, sentinel, end);
    const reveal = () => {
      if (!end.hidden) return;
      end.hidden = false;
      end.classList.add("in");
    };
    // the end is reached when the last line of text comes into view (not on a timer, not on the first scroll)
    new IntersectionObserver((seen) => { if (seen.some((e) => e.isIntersecting)) reveal(); }, { root: scroller, threshold: 0 }).observe(sentinel);
    skip.addEventListener("click", (ev) => { ev.preventDefault(); real?.scrollIntoView({ block: "start" }); real?.setAttribute("tabindex", "-1"); real?.focus(); });
    const sync = () => { agree.disabled = !box.checked || (!!needCode && code.value.trim().length < 4); };
    box.addEventListener("change", sync);
    code.addEventListener("input", () => { err.textContent = ""; sync(); });
    code.addEventListener("keydown", (ev) => { if (ev.key === "Enter" && !agree.disabled) agree.click(); });
    agree.addEventListener("click", async () => {
      if (needCode) {
        agree.disabled = true;
        try {
          await api.access(code.value.trim());
        } catch (e) {
          err.textContent = e instanceof ApiError ? e.message : "Could not reach the server. Please try again.";
          sync();
          return;
        }
        invite.set(code.value.trim());
      }
      localStorage.setItem(KEY, version); overlay.remove(); resolve();
    });
    const overlay = el("div", { class: "eula-screen", role: "dialog", "aria-modal": "true", "aria-label": "User agreement" }, scroller);
    document.body.append(overlay);
    scroller.focus();
  });
}
