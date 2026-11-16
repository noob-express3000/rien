import "./styles.css";
import { api, saved } from "./api";
import { bootSequence, maybeIntro } from "./boot";
import { chatView } from "./chat";
import { consentView } from "./consent";
import { ensureEula } from "./eula";
import { ENDED, routes } from "./frame";
import { gameView } from "./games";
import { quizView } from "./quiz";
import { revealView } from "./reveal";

routes.consent = consentView;
routes.reveal = revealView;
routes.quiz = quizView;
routes.game = gameView;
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

async function boot(): Promise<void> {
  await bootSequence();
  await maybeIntro();
  await resume();
}

void boot();
