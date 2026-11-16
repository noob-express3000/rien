// The consent screen: disclosure, three boxes, invite code.
import { api, saved, type Saved, type Turn } from "./api";
import { chatView } from "./chat";
import { el } from "./dom";
import { errorText, setSession, shell } from "./frame";
import { sound } from "./sound";


export async function consentView(): Promise<void> {
  setSession(null, null);
  const status = el("p", { class: "status", role: "status" }, "Preparing…");
  shell(status);
  let created;
  try { created = await api.createSession(); } catch (e) { status.textContent = errorText(e); return; }

  const code = el("input", { id: "code", type: "text", autocomplete: "off", spellcheck: false, placeholder: "Invite code" });
  const boxes = ["I consent to taking part, as described above.",
    "I am 18 or over.",
    "I understand I am talking to an AI that will profile me and may try to persuade me."].map((label, i) =>
    el("label", { class: "check" }, el("input", { type: "checkbox", id: `c${i}` }), label));
  const begin = el("button", { class: "primary", disabled: true, type: "submit" }, "Begin");
  const err = el("p", { class: "error", role: "alert" });
  const sync = () => {
    const ok = boxes.every((b) => (b.querySelector("input") as HTMLInputElement).checked) && code.value.trim().length >= 4;
    begin.disabled = !ok;
  };
  boxes.forEach((b) => b.addEventListener("change", sync));
  code.addEventListener("input", sync);

  const form = el("form", { class: "card" },
    el("h2", {}, "Before you begin"),
    el("p", { class: "disclosure" }, created.disclosure),
    ...boxes,
    el("label", { class: "field" }, "Invite code", code),
    err,
    el("div", { class: "row" },
      begin,
      el("button", { type: "button", class: "ghost", onclick: () => { shell(el("p", {}, "No problem. Nothing was recorded. You can close this tab.")); } }, "I do not consent")));
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    sound.unlock(); // the Begin click is the user gesture that allows audio
    begin.disabled = true;
    err.textContent = "";
    try {
      const r = await api.consent(created.session_id, code.value.trim());
      const s: Saved = { id: created.session_id, token: r.token };
      saved.set(s);
      const first: Turn[] = r.opener ? [{ turn_id: r.opener.turn_id, ordinal: 1, speaker: "ENTITY", text: r.opener.entity_text }] : [];
      chatView(s, first, 0, "ACTIVE", []);  // the participant speaks first
    } catch (e) { err.textContent = errorText(e); sync(); }
  });
  shell(form);
}
