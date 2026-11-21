// From a signed agreement (eula.ts) straight into the chat. The invite code was entered at the end of the agreement; a code that
// stops working (switched off) sends the person back there, and a code at its daily limit says so.
import { ApiError, api, invite, saved, type Saved, type Turn } from "./api";
import { chatView } from "./chat";
import { el } from "./dom";
import { ensureEula } from "./eula";
import { errorText, setSession, shell } from "./frame";
import { sound } from "./sound";

export async function consentView(): Promise<void> {
  setSession(null, null);
  const status = el("p", { class: "status", role: "status" }, "Opening…");
  shell(status);
  let created;
  try { created = await api.createSession(); } catch (e) { return failed(errorText(e)); }

  if (created.invite_required && !invite.get()) { await ensureEula(); return consentView(); }
  try {
    const r = await api.consent(created.session_id, created.invite_required ? invite.get() : "");
    const s: Saved = { id: created.session_id, token: r.token };
    saved.set(s);
    sound.unlock();
    const first: Turn[] = r.opener ? [{ turn_id: r.opener.turn_id, ordinal: 1, speaker: "ENTITY", text: r.opener.entity_text }] : [];
    chatView(s, first, 0, "ACTIVE", []);  // the participant speaks first
  } catch (e) {
    if (e instanceof ApiError && e.code === "invalid_code") { invite.clear(); await ensureEula(); return consentView(); }
    failed(errorText(e));
  }
}

function failed(message: string): void {
  shell(el("div", { class: "card narrow" }, el("p", { class: "error", role: "alert" }, message),
    el("button", { class: "primary", type: "button", onclick: () => void consentView() }, "Try again")));
}
