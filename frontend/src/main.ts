import "./styles.css";
import { analyseView } from "./analyse";
import { ApiError, api, saved } from "./api";
import { bootSequence, maybeIntro } from "./boot";
import { chatSnapshot, chatView } from "./chat";
import { consentView } from "./consent";
import { ensureEula } from "./eula";
import { el } from "./dom";
import { at, routes } from "./frame";
import { installKeyScroll } from "./keyscroll";
import { revealView } from "./reveal";
import { studyView } from "./study";

installKeyScroll();  // Up/Down/Page keys scroll every view
routes.consent = consentView;
routes.reveal = revealView;
routes.study = studyView;
routes.analyse = analyseView;
routes.resume = resume;

/** Put the right view on the canvas for this browser's session: the chat (live or ended, if this tab has it open), or the
 *  invite screen. Chat.ts's own snapshot wins whenever one exists -- live or already ended -- so coming back from Reveal,
 *  Study or Analyse always finds the chat exactly where it was, frozen transcript included (owner, 2026-11-25: no more
 *  "start a new chat?" just for looking at an ended one). A view that never opened the chat this tab (a fresh page load, or
 *  another tab) falls through to a server read -- this used to send an ended session straight to Reveal instead, discarding
 *  the `turns` the same response already carried, which made the frozen transcript permanently unreachable after a single
 *  reload (owner, 2026-12-02: "chat is not accessible after a single reload from within the reveal... fix this system
 *  wide"): goChat() has no path except resume() for an ended chat, and goReveal()/goStudy()/goAnalyse() never restore a
 *  snapshot either, so every one of them hit the same wall once a reload happened anywhere. Always landing on Chat first
 *  (never Reveal) fixes all of those at once, since Chat always has a live, working "Reveal" item in the menu once it has
 *  built the frozen transcript and told the frame the session is ended (chatView's own lock() does that), but nothing can
 *  ever route the other way once Reveal has already discarded the turns it was sent. */
async function resume(): Promise<void> {
  const s = saved.get();
  if (!s) { await ensureEula(); return consentView(); }
  const known = chatSnapshot(s.id);
  if (known) { at("chat"); chatView(s, known.turns, known.count, known.status, known.spotted); return; }
  try {
    const cur = await api.session(s);
    at("chat");
    chatView(s, cur.turns, cur.turn_count, cur.status, cur.spotted_turn_ids ?? []);
  } catch (e) {
    // only a token the server refuses or no longer knows is dropped; a dropped connection keeps it (the page offers a reload)
    if (!(e instanceof ApiError && [401, 403, 404, 410].includes(e.status))) throw e;
    saved.clear();
    return consentView();
  }
}

/** After a deploy, an open tab is running the old page: say so once and offer a reload (the chat is safe on the server). */
window.addEventListener("rien:stale", (ev) => {
  const served = (ev as CustomEvent<string>).detail;
  const reload = () => { sessionStorage.setItem("rien.reloaded-for", served); location.reload(); };
  const t = el("div", { class: "toast", role: "status" },
    el("span", {}, "A new version of this page is out. Reload to get it; your chat is safe on the server."),
    el("button", { type: "button", class: "small", onclick: reload }, "RELOAD"),
    el("button", { type: "button", class: "ghost small", onclick: () => t.remove() }, "LATER"));
  // never over the boot screen or the intro: wait until they are gone
  const show = () => { if (document.querySelector(".boot-overlay, .intro-screen")) window.setTimeout(show, 500); else document.body.append(t); };
  show();
});

/** If something unexpected throws, say so once and offer a reload. The chat lives on the server, so a reload loses nothing. */
let toastUp = false;
function safetyNet(): void {
  const show = () => {
    if (toastUp) return;
    toastUp = true;
    const close = () => { t.remove(); window.setTimeout(() => { toastUp = false; }, 15_000); };
    const t = el("div", { class: "toast", role: "alert" },
      el("span", {}, "Something broke on this page. Your chat is safe on the server."),
      el("button", { type: "button", class: "small", onclick: () => location.reload() }, "RELOAD"),
      el("button", { type: "button", class: "ghost small", onclick: close }, "DISMISS"));
    document.body.append(t);
  };
  window.addEventListener("unhandledrejection", show);
  window.addEventListener("error", (ev) => { if (!/ResizeObserver/.test(ev.message)) show(); });
}

async function boot(): Promise<void> {
  safetyNet();
  await bootSequence();
  await maybeIntro();
  await ensureEula();  // also asks a browser that signed before invite codes existed for its code
  await resume();
}

void boot();
