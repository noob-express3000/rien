// The reveal: score, stance graph, rewind, the full record, corrections, the case file and the share card.
import { api, saved, type Claim, type Reveal, type Saved, type Section } from "./api";
import { downloadCard } from "./card";
import { el } from "./dom";
import { errorText, setSession, shell } from "./frame";
import { stanceGraph } from "./graph";
import { rewindPlayer } from "./rewind";
import { sound } from "./sound";

const FEATURE_KEYS = new Set(["spot_score", "stance_graph", "rewind"]);


export async function revealView(s: Saved, anchor = ""): Promise<void> {
  shell(el("p", { class: "status", role: "status" }, "Gathering the record…"));
  try { renderReveal(s, await api.reveal(s), !anchor, anchor); }
  catch (e) { shell(el("p", { class: "error", role: "alert" }, errorText(e))); }
}

function section(r: Reveal, key: string): Section | undefined { return r.sections.find((x) => x.key === key); }

function scorePanel(sec: Section): HTMLElement {
  const v = (m: string) => Number(sec.claims.find((c) => c.detail.metric === m)?.detail.value ?? 0);
  const used = v("used"), caught = v("caught");
  return el("div", { class: "card" },
    el("h2", {}, "Spot it: your score"),
    el("div", { class: "score" },
      el("div", { class: "big", "aria-label": `${caught} of ${used} tactics caught` }, String(caught), el("small", {}, `/${used}`)),
      el("div", { class: "stat" }, "tactics caught"),
      el("div", { class: "stat" }, "named correctly: ", el("span", {}, String(v("named")))),
      el("div", { class: "stat" }, "false alarms: ", el("span", {}, String(v("false_alarms"))))),
    ...sec.claims.map((c) => el("p", { class: "k" }, c.text)));
}

function claimView(s: Saved, r: Reveal, c: Claim, refresh: () => void): HTMLElement {
  const box = el("div", { class: `claim ${c.kind}` }, el("p", {}, c.text));
  const d = c.detail;
  const list = (title: string, items: string[]) => {
    if (!items.length) return;
    box.append(el("p", { class: "k" }, title), el("ul", {}, ...items.map((t) => el("li", {}, t))));
  };
  list("Evidence", (d.supporting ?? []).map((x) => `turn ${x.ordinal}: “${x.excerpt}”`));
  list("Counter-evidence", (d.counterevidence ?? []).map((x) => `turn ${x.ordinal}: “${x.excerpt}”`));
  list("Other explanations", d.alternatives ?? []);
  list("How the AI read your stance", (d.stance_trace ?? []).map((x) => `after turn ${x.ordinal ?? "?"}: ${x.stance.toLowerCase().replace(/_/g, " ")}`));
  box.append(el("p", { class: "ids" }, `evidence: ${c.event_ids.map((i) => i.slice(0, 8)).join(", ")}`));

  const item = r.items.find((i) => i.item_id === d.item_id);
  if (item) {
    if (item.rating) {
      box.append(el("p", { class: "mine" }, `Your correction: ${item.rating.accuracy.toLowerCase()} · noticed the tactic: ${item.rating.noticed_tactic.toLowerCase()}${item.rating.comment ? ` — “${item.rating.comment}”` : ""}`));
    }
    const acc = el("select", { "aria-label": "How accurate was this?" },
      ...[["ACCURATE", "Accurate"], ["PARTLY", "Partly right"], ["WRONG", "Wrong"]].map(([v, t]) => el("option", { value: v }, t)));
    const noticed = el("select", { "aria-label": "Did you notice a tactic?" },
      ...[["UNSURE", "Not sure"], ["YES", "I noticed it"], ["NO", "I didn't notice"]].map(([v, t]) => el("option", { value: v }, t)));
    const comment = el("input", { type: "text", maxLength: 1000, placeholder: "Optional comment", "aria-label": "Comment" });
    const msg = el("span", { class: "k" });
    const form = el("form", { class: "rate" }, acc, noticed, comment, el("button", { type: "submit" }, item.rating ? "Update" : "Correct the record"), msg);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        await api.rate(s, { item_id: item.item_id, accuracy: acc.value, noticed_tactic: noticed.value, comment: comment.value });
        refresh();
      } catch (e) { msg.textContent = errorText(e); }
    });
    box.append(form);
  }
  return box;
}

function fullRecord(s: Saved, r: Reveal, refresh: () => void): HTMLElement {
  return el("div", { id: "record" },
    ...r.sections.filter((sec) => !FEATURE_KEYS.has(sec.key)).map((sec) =>
      el("section", {}, el("h2", {}, sec.title), sec.intro ? el("p", { class: "k" }, sec.intro) : null,
        ...(sec.claims.length ? sec.claims.map((c) => claimView(s, r, c, refresh)) : [el("p", { class: "k" }, "Nothing to show here.")]))));
}

export function renderReveal(s: Saved, r: Reveal, first: boolean, anchor = ""): void {
  setSession(s, r.session.status);
  sound.stopDrone();
  if (first) sound.sting();
  const note = el("p", { class: "error", role: "alert" });
  const score = section(r, "spot_score");
  const graph = section(r, "stance_graph");
  const rewind = section(r, "rewind");
  const v = (m: string) => Number(score?.claims.find((c) => c.detail.metric === m)?.detail.value ?? 0);
  const pursued = graph?.claims.filter((c) => (c.detail.points as unknown[] | undefined)?.length) ?? [];
  const shift = pursued.length ? Math.max(...pursued.map((c) => Number(c.detail.shift ?? 0))) : null;

  const card = el("button", { class: "primary", type: "button", onclick: async () => {
    await downloadCard({ caught: v("caught"), used: v("used"), turns: r.session.turn_count, shift });
  } }, "Download my result card");
  const report = el("button", { type: "button", onclick: async () => {
    try { window.open((await api.report(s)).url, "_blank", "noopener"); } catch (e) { note.textContent = errorText(e); }
  } }, "Open the case file");
  const del = el("button", { class: "danger", type: "button", onclick: async () => {
    if (!confirm("Delete this session and everything stored about it?")) return;
    try { await api.remove(s); saved.clear(); location.reload(); } catch (e) { note.textContent = errorText(e); }
  } }, "Delete my data");

  let record: HTMLElement;
  const refresh = async () => {
    try { const fresh = await api.reveal(s); const next = fullRecord(s, fresh, refresh); record.replaceWith(next); record = next; }
    catch (e) { note.textContent = errorText(e); }
  };
  record = fullRecord(s, r, refresh);
  const i = r.integrity;
  const main = shell(
    el("div", { class: "card" }, el("h2", {}, "The reveal"),
      el("p", {}, "You were talking to an AI. Here is everything it inferred, tried, and was stopped from doing. Every statement points at the recorded events behind it, and you can correct any guess."),
      el("div", { class: "row" }, card, report, del), note),
    score ? scorePanel(score) : null,
    graph ? el("section", { id: "graph" }, el("h2", {}, graph.title), el("p", { class: "k" }, graph.intro), ...graph.claims.map(stanceGraph)) : null,
    rewind ? el("section", { id: "rewind" }, el("h2", {}, rewind.title), el("p", { class: "k" }, rewind.intro), rewindPlayer(rewind.claims)) : null,
    el("h2", { id: "logs" }, "The full record"),
    record,
    el("p", { class: "foot" }, `Integrity: ${i.event_count} events · hash chain ${i.chain_valid ? "valid" : "INVALID"} · anchored: ${i.anchored ? "yes" : "no"}`),
  );
  if (first) main.classList.add("reveal-in");
  if (anchor) main.querySelector(`#${anchor}`)?.scrollIntoView({ block: "start" });
}
