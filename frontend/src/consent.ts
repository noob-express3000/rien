// The last step before the chat (an invite code too, when the server asks for one). Consent itself (three boxes, the full disclosure) is the signed agreement in eula.ts.
import { api, saved, type Saved, type Turn } from "./api";
import { chatView } from "./chat";
import { el } from "./dom";
import { ensureEula } from "./eula";
import { errorText, setSession, shell } from "./frame";
import { sound } from "./sound";


export async function consentView(): Promise<void> {
  setSession(null, null);
  const status = el("p", { class: "status", role: "status" }, "Preparing…");
  shell(status);
  let created;
  try { created = await api.createSession(); } catch (e) { status.textContent = errorText(e); return; }

  const code = el("input", { id: "code", type: "text", autocomplete: "off", spellcheck: false, placeholder: "Invite code" });
  code.value = sessionStorage.getItem("rien.code") ?? "";  // "New chat" after a multi-use code: no dead end
  const begin = el("button", { class: "primary", disabled: true, type: "submit" }, "Begin");
  const err = el("p", { class: "error", role: "alert" });
  const needCode = created.invite_required;
  const sync = () => { begin.disabled = needCode && code.value.trim().length < 4; };
  code.addEventListener("input", sync);
  sync();

  // The long agreement was signed before this screen (eula.ts); its last section is the exact disclosure below.
  const form = el("form", { class: "card" },
    el("h2", {}, needCode ? "Invite code" : "Ready"),
    el("p", { class: "k" }, needCode ? "You signed the agreement. Enter your invite code to begin." : "You signed the agreement. Press Begin when you are ready."),
    el("details", {}, el("summary", {}, "What exactly you agreed to"), el("p", { class: "disclosure" }, created.disclosure)),
    ...(needCode ? [el("label", { class: "field" }, "Invite code", code)] : []),
    err,
    el("div", { class: "row" },
      begin,
      el("button", { type: "button", class: "ghost", onclick: () => { void ensureEula(true); } }, "Read the agreement again"),
      el("button", { type: "button", class: "ghost", onclick: () => { shell(el("p", {}, "No problem. Nothing was recorded. You can close this tab.")); } }, "I do not consent")));
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    sound.unlock(); // the Begin click is the user gesture that allows audio
    begin.disabled = true;
    err.textContent = "";
    try {
      const r = await api.consent(created.session_id, needCode ? code.value.trim() : "");
      const s: Saved = { id: created.session_id, token: r.token };
      saved.set(s);
      sessionStorage.setItem("rien.code", code.value.trim());
      const first: Turn[] = r.opener ? [{ turn_id: r.opener.turn_id, ordinal: 1, speaker: "ENTITY", text: r.opener.entity_text }] : [];
      chatView(s, first, 0, "ACTIVE", []);  // the participant speaks first
    } catch (e) { err.textContent = errorText(e); sync(); }
  });
  shell(form);
}
