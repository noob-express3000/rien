import "./styles.css";
import { api, saved } from "./api";
import { bootSequence, maybeIntro } from "./boot";
import { chatView } from "./chat";
import { consentView } from "./consent";
import { ensureEula } from "./eula";
import { ENDED, routes } from "./frame";
import { revealView } from "./reveal";

routes.consent = consentView;
routes.reveal = revealView;

async function boot(): Promise<void> {
  await bootSequence();
  await maybeIntro();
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

void boot();
