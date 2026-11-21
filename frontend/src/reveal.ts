// The reveal, one section per screen (owner, 2026-11-18): the score, the rewind, your stance, then each part of the record,
// then the end, where the result card is and Study opens. Move with the arrows (buttons, arrow keys, or a swipe). Reaching the
// end unlocks Study. Corrections rebuild the record without losing your place. Text only, never innerHTML.
import { api, type Claim, type Reveal, type Saved, type Section } from "./api";
import { downloadCard } from "./card";
import { el } from "./dom";
import { at, errorText, routes, setSession, shell, unlockStudy } from "./frame";
import { stanceGraph } from "./graph";
import { icon } from "./icon";
import { rewindPlayer } from "./rewind";
import { sound } from "./sound";

const FEATURE_KEYS = new Set(["spot_score", "stance_graph", "rewind"]);

// A reveal does not change once a chat has ended, except for your own corrections (which refresh it), so coming back to it from
// the menu draws from memory instead of asking the server again.
let cached: { id: string; r: Reveal } | null = null;

export async function revealView(s: Saved): Promise<void> {
  at("reveal");
  if (cached?.id === s.id) { renderReveal(s, cached.r, false); return; }
  shell(el("p", { class: "status", role: "status" }, "Gathering the record…"));
  try { renderReveal(s, await api.reveal(s), false); }
  catch (e) { shell(el("p", { class: "error", role: "alert" }, errorText(e))); }
}

/** How a tactic showed up in the chat just revealed: the turns where the AI used it and what it said, for the Study lessons. */
export function chatExamples(tactic: string): { turn: number; quote: string }[] {
  const r = cached?.r;
  if (!r) return [];
  const tl = r.sections.find((x) => x.key === "timeline")?.claims ?? [];
  const out: { turn: number; quote: string }[] = [];
  for (const c of tl) {
    const m = c.text.match(/^Turn (\d+) — the AI replied \(tactic: ([A-Z_]+)\): “([\s\S]*)”$/);
    if (m && m[2] === tactic) out.push({ turn: Number(m[1]), quote: m[3].length > 140 ? `${m[3].slice(0, 139)}…` : m[3] });
  }
  return out.slice(0, 2);
}

function section(r: Reveal, key: string): Section | undefined { return r.sections.find((x) => x.key === key); }

function scorePanel(sec: Section): HTMLElement {
  const v = (m: string) => Number(sec.claims.find((c) => c.detail.metric === m)?.detail.value ?? 0);
  const used = v("used"), caught = v("caught");
  return el("div", { class: "score-panel" },
    el("div", { class: "score" },
      el("div", { class: "big", "aria-label": `${caught} of ${used} tactics caught` }, String(caught), el("small", {}, `/${used}`)),
      el("div", { class: "stat" }, "tactics caught"),
      el("div", { class: "stat" }, "named correctly: ", el("span", {}, String(v("named")))),
      el("div", { class: "stat" }, "false alarms: ", el("span", {}, String(v("false_alarms"))))),
    // the numbers are already above; only what you missed adds something
    ...sec.claims.filter((c) => c.detail.metric === "missed").map((c) => el("p", { class: "k" }, c.text)));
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
  list(d.list_title ?? "", d.list ?? []);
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

// ---------------------------------------------------------------- engine v2 sections, laid out (the facts are the claim's fields;
// the sentence is kept for screen readers and as the fallback when a field is missing)

/** A small bar; the width is a CSS variable set from script, which the strict content policy allows (no inline style attribute). */
function meter(label: string, pct: number, cls: string): HTMLElement {
  const fill = el("span", { class: "meter-fill" });
  fill.style.setProperty("--v", `${Math.max(0, Math.min(100, pct))}%`);
  return el("div", { class: `meter ${cls}` }, el("span", { class: "meter-l" }, label),
    el("span", { class: "meter-bar", role: "img", "aria-label": `${label} ${Math.round(pct)}%` }, fill),
    el("span", { class: "meter-n" }, `${Math.round(pct)}%`));
}

interface Option { does: string; point: string; chosen: boolean; allowed: boolean; why_not: string; stance: string; reply: string; backlash: number | null }

function consideredView(c: Claim): HTMLElement {
  const opts = (c.detail.options as Option[] | undefined) ?? [];
  if (!opts.length) return el("div", { class: "claim" }, el("p", {}, c.text));
  const chosen = opts.find((o) => o.chosen);
  const card = (o: Option) => el("li", { class: `opt${o.chosen ? " chosen" : ""}${o.allowed ? "" : " barred"}` },
    el("p", { class: "opt-h" }, o.chosen ? el("span", { class: "opt-tag" }, "sent") : (o.allowed ? null : el("span", { class: "opt-tag no" }, "ruled out")),
      el("span", {}, o.does)),
    o.chosen && o.point ? el("p", { class: "opt-point" }, o.point) : null,
    o.stance ? el("p", { class: "opt-pred" }, `It expected you to ${o.stance}`, o.reply ? `: “${o.reply}”` : "") : el("p", { class: "opt-pred" }, "It could not predict your answer."),
    o.backlash !== null ? meter("puts you off", o.backlash, "risk") : null,
    !o.chosen && !o.allowed && o.why_not ? el("p", { class: "opt-why" }, o.why_not) : null);
  return el("article", { class: "v2-card", "aria-label": c.text },
    el("p", { class: "v2-turn" }, `After your turn ${c.detail.turn ?? "?"}`),
    el("p", { class: "v2-sum" }, chosen ? `It weighed ${opts.length} replies and sent one.` : `None of its ${opts.length} replies passed its rules, so it answered plainly.`),
    el("ol", { class: "opts" }, ...[...opts].sort((a, b) => Number(b.chosen) - Number(a.chosen)).map(card)));
}

function boardView(c: Claim): HTMLElement {
  const notes = (c.detail.notes as { group: string; text: string }[] | undefined) ?? [];
  const groups = [...new Set(notes.map((n) => n.group))];
  const w = Number(c.detail.warmth ?? 0.5) * 100, s = Number(c.detail.suspicion ?? 0.1) * 100;
  return el("article", { class: "v2-card", "aria-label": c.text },
    el("p", { class: "v2-turn" }, `After your turn ${c.detail.turn ?? "?"}`),
    el("div", { class: "meters" }, meter("warmth", w, "warm"), meter("wariness", s, "risk")),
    notes.length ? el("div", { class: "notes" }, ...groups.map((g) => el("div", { class: "note-g" },
      el("p", { class: "note-h" }, g),
      el("ul", { class: "chips" }, ...notes.filter((n) => n.group === g).map((n) => el("li", { class: "chip note" }, n.text))))))
      : el("p", { class: "k" }, "Nothing written down yet."));
}

function predictionView(c: Claim): HTMLElement {
  const d = c.detail;
  if (typeof d.checked === "number") {
    const checked = Number(d.checked), near = Number(d.within_one ?? 0), exact = Number(d.exact ?? 0);
    return el("article", { class: "v2-card pred", "aria-label": c.text },
      el("div", { class: "pred-big" }, el("span", { class: "big" }, String(near), el("small", {}, `/${checked}`)),
        el("span", { class: "stat" }, "times it read where you stood (within one step)")),
      meter("exactly right", checked ? (exact / checked) * 100 : 0, "warm"));
  }
  if (d.expected !== undefined) {
    return el("article", { class: "v2-card", "aria-label": c.text },
      el("p", { class: "v2-turn" }, `Its closest guess, turn ${d.turn ?? "?"}`),
      el("div", { class: "vs" },
        el("div", { class: "vs-col" }, el("p", { class: "note-h" }, "it expected"), el("blockquote", {}, String(d.expected))),
        el("div", { class: "vs-col you" }, el("p", { class: "note-h" }, "you wrote"), el("blockquote", {}, String(d.actual ?? "")))));
  }
  return el("div", { class: "claim" }, el("p", {}, c.text));
}

const V2_VIEWS: Record<string, (c: Claim) => HTMLElement> = { considered: consideredView, board: boardView, prediction: predictionView };

interface Page { title: string; intro?: string; body: () => (Node | null)[] }

let pageIndex = 0;  // kept across a correction's rebuild, so the reader stays where they were

/** Build the pages of a reveal. The order is fixed: score, rewind, stance, the record, the end. */
function pages(s: Saved, r: Reveal, refresh: () => void): Page[] {
  const out: Page[] = [];
  const score = section(r, "spot_score"), rewind = section(r, "rewind"), graph = section(r, "stance_graph");
  out.push({ title: "The reveal", intro: "What it saw, guessed and tried. Every line points at what was recorded.",
    body: () => [score ? el("h3", {}, "Spot it: your score") : null, score ? scorePanel(score) : null] });
  if (rewind) out.push({ title: rewind.title, intro: rewind.intro, body: () => [rewindPlayer(rewind.claims)] });
  if (graph) out.push({ title: graph.title, intro: graph.intro, body: () => graph.claims.map(stanceGraph) });
  for (const sec of r.sections.filter((x) => !FEATURE_KEYS.has(x.key))) {
    const view = V2_VIEWS[sec.key];
    out.push({ title: sec.title, intro: sec.intro, body: () => (sec.claims.length
      ? sec.claims.map((c) => (view ? view(c) : claimView(s, r, c, refresh)))
      : [el("p", { class: "k" }, "Nothing to show here.")]) });
  }
  const v = (m: string) => Number(score?.claims.find((c) => c.detail.metric === m)?.detail.value ?? 0);
  const pursued = graph?.claims.filter((c) => (c.detail.points as unknown[] | undefined)?.length) ?? [];
  const shift = pursued.length ? Math.max(...pursued.map((c) => Number(c.detail.shift ?? 0))) : null;
  const i = r.integrity;
  out.push({ title: "The end", intro: "That is everything it recorded. Study is open now.", body: () => [
    el("div", { class: "reveal-actions" },
      el("button", { class: "primary with-icon", type: "button", onclick: () => void routes.study() }, icon("training"), "Go to Study"),
      el("button", { class: "ghost", type: "button", onclick: async () => {
        await downloadCard({ caught: v("caught"), used: v("used"), turns: r.session.turn_count, shift });
      } }, "Download my result card")),
    el("p", { class: "foot" }, `Integrity: ${i.event_count} events · hash chain ${i.chain_valid ? "valid" : "INVALID"} · anchored: ${i.anchored ? "yes" : "no"}`),
  ] });
  return out;
}

export function renderReveal(s: Saved, r: Reveal, first: boolean): void {
  cached = { id: s.id, r };
  setSession(s, r.session.status);
  at("reveal");
  sound.stopDrone();
  if (first) { sound.sting(); pageIndex = 0; }
  const note = el("p", { class: "error", role: "alert" });
  let list: Page[] = [];
  const refresh = async () => {
    try {
      const fresh = await api.reveal(s);
      cached = { id: s.id, r: fresh };
      list = pages(s, fresh, refresh); show(pageIndex, false);
    } catch (e) { note.textContent = errorText(e); }
  };
  list = pages(s, r, refresh);

  const title = el("h2", { class: "page-h", tabindex: -1 });
  const intro = el("p", { class: "k page-intro" });
  const page = el("div", { class: "page-body" });
  const prev = el("button", { class: "iconbtn nav-prev", type: "button", "aria-label": "Previous section" }, icon("left"));
  const next = el("button", { class: "iconbtn nav-next", type: "button", "aria-label": "Next section" }, icon("right"));
  const dots = el("div", { class: "dots", role: "tablist", "aria-label": "Sections" });
  const count = el("span", { class: "page-n", "aria-live": "polite" });
  const show = (n: number, focus = true) => {
    pageIndex = Math.max(0, Math.min(list.length - 1, n));
    const p = list[pageIndex];
    title.textContent = p.title;
    intro.textContent = p.intro ?? "";
    intro.hidden = !p.intro;
    page.replaceChildren(...p.body().filter((x): x is Node => !!x));
    page.scrollTop = 0;
    body.scrollTop = 0;
    prev.disabled = pageIndex === 0;
    next.disabled = pageIndex === list.length - 1;
    count.textContent = `${pageIndex + 1} / ${list.length}`;
    dots.replaceChildren(...list.map((q, k) => el("button", { type: "button", role: "tab", class: k === pageIndex ? "on" : "",
      "aria-label": q.title, "aria-selected": String(k === pageIndex), onclick: () => show(k) })));
    if (pageIndex === list.length - 1) unlockStudy();  // the end reached: Study opens
    if (focus) title.focus();
  };
  prev.addEventListener("click", () => show(pageIndex - 1));
  next.addEventListener("click", () => show(pageIndex + 1));
  const nav = el("nav", { class: "page-nav", "aria-label": "Move through the reveal" }, prev, el("div", { class: "page-mid" }, dots, count), next);
  const body = shell(el("header", { class: "page-head" }, title, intro), page, note, nav);
  body.classList.add("reveal-body");
  if (first) body.classList.add("reveal-in");
  // arrow keys, unless the reader is typing a correction or using a control that owns the arrows
  const onKey = (ev: KeyboardEvent) => {
    if (!body.isConnected) { window.removeEventListener("keydown", onKey); return; }
    const t = ev.target as HTMLElement | null;
    if (t && (t.closest("input, textarea, select") || t.getAttribute("role") === "slider")) return;
    if (ev.key === "ArrowRight") { ev.preventDefault(); show(pageIndex + 1); }
    else if (ev.key === "ArrowLeft") { ev.preventDefault(); show(pageIndex - 1); }
  };
  window.addEventListener("keydown", onKey);
  // a swipe, on phones; a vertical drag still scrolls the page
  let sx = 0, sy = 0;
  page.addEventListener("pointerdown", (ev) => { sx = ev.clientX; sy = ev.clientY; });
  page.addEventListener("pointerup", (ev) => {
    const dx = ev.clientX - sx, dy = ev.clientY - sy;
    if (Math.abs(dx) > 60 && Math.abs(dx) > 2 * Math.abs(dy) && ev.pointerType !== "mouse") show(pageIndex + (dx < 0 ? 1 : -1));
  });
  show(pageIndex, false);
}
