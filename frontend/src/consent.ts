// From a signed agreement (eula.ts) straight into the chat. The only screen here is the invite code, when the server asks for one.
import { api, saved, type Saved, type Turn } from "./api";
import { chatView } from "./chat";
import { el } from "./dom";
import { errorText, setSession, shell } from "./frame";
import { sound } from "./sound";

export async function consentView(): Promise<void> {
  setSession(null, null);
  const status = el("p", { class: "status", role: "status" }, "Opening…");
  shell(status);
  let created;
  try { created = await api.createSession(); } catch (e) { return failed(errorText(e)); }

  const start = async (code: string): Promise<string | null> => {
    try {
      const r = await api.consent(created.session_id, code);
      const s: Saved = { id: created.session_id, token: r.token };
      saved.set(s);
      if (code) sessionStorage.setItem("rien.code", code);  // a multi-use code carries over to the next chat
      const first: Turn[] = r.opener ? [{ turn_id: r.opener.turn_id, ordinal: 1, speaker: "ENTITY", text: r.opener.entity_text }] : [];
      chatView(s, first, 0, "ACTIVE", []);  // the participant speaks first
      return null;
    } catch (e) { return errorText(e); }
  };

  if (!created.invite_required) {
    const err = await start("");
    if (err) failed(err);
    return;
  }

  const code = el("input", { id: "code", type: "text", autocomplete: "off", spellcheck: false, placeholder: "Invite code",
    "aria-label": "Invite code" });
  code.value = sessionStorage.getItem("rien.code") ?? "";
  const begin = el("button", { class: "primary", type: "submit" }, "Begin");
  const err = el("p", { class: "error", role: "alert" });
  const sync = () => { begin.disabled = code.value.trim().length < 4; };
  code.addEventListener("input", sync);
  sync();
  const form = el("form", { class: "card narrow" }, el("h2", {}, "Invite code"), code, err, el("div", { class: "row" }, begin));
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    sound.unlock();  // the click is the gesture that allows audio
    begin.disabled = true;
    err.textContent = (await start(code.value.trim())) ?? "";
    sync();
  });
  shell(form);
}

function failed(message: string): void {
  shell(el("div", { class: "card narrow" }, el("p", { class: "error", role: "alert" }, message),
    el("button", { class: "primary", type: "button", onclick: () => void consentView() }, "Try again")));
}
