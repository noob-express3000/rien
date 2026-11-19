import "./styles.css";
import { api, saved } from "./api";
import { bootSequence, maybeIntro } from "./boot";
import { chatView } from "./chat";
import { consentView } from "./consent";
import { ensureEula } from "./eula";
import { el } from "./dom";
import { ENDED, routes } from "./frame";
import { GAMES, gameView } from "./arcade";
import { levelBadge } from "./arcade/kit";
import { mazeCleared } from "./arcade/games/maze";
import { quizView } from "./quiz";
import { revealView } from "./reveal";

routes.consent = consentView;
routes.reveal = revealView;
routes.quiz = quizView;
routes.game = (id) => gameView(id);
routes.games = () => GAMES;
routes.badge = (id) => (GAMES.find((g) => g.id === id)?.fair ? "" : levelBadge(id));
// the colour themes: unlocked by clearing the maze (or, for anyone who already had them, by the retired campaign)
routes.unlocked = () => mazeCleared() || JSON.parse(localStorage.getItem("rien.campaign") ?? "{}")?.done === true;
routes.resume = resume;

/** Put the right view on the canvas for this browser's session: the chat, the reveal, or the invite screen. */
async function resume(): Promise<void> {
  const s = saved.get();
  if (!s) { await ensureEula(); return consentView(); }
  try {
    const cur = await api.session(s);
    if (ENDED.includes(cur.status)) return revealView(s);
    chatView(s, cur.turns, cur.turn_count, cur.status, cur.spotted_turn_ids ?? []);
  } catch {
    saved.clear();
    return consentView();
  }
}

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
  await resume();
}

void boot();
