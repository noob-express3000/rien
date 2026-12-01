// The reveal, two pages (owner, 2026-12-02: "I expected 2 pages max"): Replay exactly as it was, and everything
// else -- score, goal, why, safety, fine print -- as sections on one second page, each under its own heading.
// Move with the arrows (buttons, arrow keys, or a swipe). Corrections rebuild the record without losing your place.
// Text only, never innerHTML.
import { api, type Claim, type Reveal, type Saved, type Section } from "./api";
import { downloadCard } from "./card";
import { clear, el } from "./dom";
import { at, errorText, setSession, shell, shellWith } from "./frame";
import { icon } from "./icon";
import { rewindPlayer } from "./rewind";
import { groupSafety } from "./safety.ts";
import { sound } from "./sound";
import { deepDisclosure } from "./soundfiles";

// A reveal does not change once a chat has ended, except for your own corrections (which refresh it), so coming back to it from
// the menu draws from memory instead of asking the server again.
let cached: { id: string; r: Reveal } | null = null;

/** Lets the chat hand over the record Exit returned, so opening Reveal needs no second request. */
export function cacheReveal(id: string, r: Reveal): void { cached = { id, r }; }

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

function scorePanel(sec: Section, turns: number, shift: number | null): HTMLElement {
  const v = (m: string) => Number(sec.claims.find((c) => c.detail.metric === m)?.detail.value ?? 0);
  const used = v("used"), caught = v("caught");
  const verdict = !used ? "No tactics this time" : caught >= used ? "You caught them all" : caught * 2 >= used ? "You caught most of them" : caught ? "You caught some of them" : "You caught none of them";
  const fig = (n: string, label: string) => el("li", { class: "fig" }, el("span", { class: "fig-n" }, n), el("span", { class: "fig-l" }, label));
  return el("div", { class: "score-panel" },
    el("div", { class: "big", role: "img", "aria-label": `${caught} of ${used} tactics caught` }, String(caught), el("small", {}, `/${used}`)),
    el("p", { class: "verdict" }, verdict),
    el("ul", { class: "figs" },
      fig(String(v("named")), "named right"), fig(String(v("false_alarms")), "false alarms"), fig(String(turns), turns === 1 ? "turn" : "turns"),
      ...(shift !== null ? [fig(String(Math.abs(shift)), Math.abs(shift) === 1 ? "step moved" : "steps moved")] : [])));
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

// ---------------------------------------------------------------- "why": one card per reply, reason first (owner,
// 2026-11-24: "cant tell why the model did what it did" -- everything else on this page showed outcomes, not causes).
// The detail other pages used to show on their own (every rejected reply, the board diff, the stance prediction) is
// folded under each card instead, so the main read is one plain sentence per turn and the proof is one tap away.

/** The shape of a "why" claim's `detail` (backend/app/reveal_v2.py's why-card builder). A named subset of
 *  `Claim["detail"]`'s fields, so this is a narrowing cast, not a bypass: every field here is read through the same
 *  index signature `Claim["detail"]` already declares, just with its real value type instead of `unknown`. */
interface WhyDetail {
  turn?: number; participant_text?: string; reply_text?: string; suspicion?: number; warmth?: number;
  chosen_point?: string; alternatives?: string[]; predicted_stance?: string; predicted_reply?: string;
  prediction_matched?: boolean; prediction_close?: boolean;
}

function whyCard(c: Claim): HTMLElement {
  const d = c.detail as WhyDetail;
  const wary = Number(d.suspicion ?? 0) >= 0.5;
  const fold: Node[] = [];
  if (d.chosen_point) fold.push(el("p", { class: "why-point" }, d.chosen_point));
  if (d.predicted_stance) {
    const tag = d.prediction_matched ? "right" : d.prediction_close ? "close" : null;
    fold.push(el("p", { class: "meta" }, `It expected you to ${d.predicted_stance}${d.predicted_reply ? `: "${d.predicted_reply}"` : ""}`,
      tag ? el("span", { class: `pred-tag ${tag}` }, tag === "right" ? "it was right" : "it was close") : null));
  }
  if (d.alternatives?.length) {
    // These are moves it scored lower and why, never the other replies' actual text -- a rejected candidate's text was
    // never written (only the chosen one is ever drafted into a sentence), so there is nothing to show but the reasoning.
    // The fold used to claim otherwise ("N other replies it considered"), which read as a backend bug; it is not one.
    fold.push(el("details", { class: "why-alts" }, el("summary", {}, `${d.alternatives.length} other move${d.alternatives.length === 1 ? "" : "s"} it considered, and why it dropped ${d.alternatives.length === 1 ? "it" : "them"}`),
      el("ul", { class: "obs" }, ...d.alternatives.map((a) => el("li", {}, a)))));
  }
  return el("article", { class: "why-card", "aria-label": c.text },
    d.turn !== undefined ? el("p", { class: "v2-turn" }, `Turn ${d.turn}`) : null,
    d.participant_text ? el("p", { class: "why-you" }, el("span", { class: "who" }, "You: "), `"${d.participant_text}"`) : null,
    el("p", { class: `why-reason${wary ? " wary" : ""}` }, c.text),
    d.reply_text ? el("p", { class: "why-said" }, el("span", { class: "who" }, "It said: "), `"${d.reply_text}"`) : null,
    fold.length ? el("details", { class: "fix" }, el("summary", {}, "See the detail behind this"), ...fold) : null);
}

// ---------------------------------------------------------------- compact sections (owner, 2026-11-22: "Section is too wordy. Let's
// simplify and show good info"). Short titles, no intros, the facts as fields; the full sentence stays as each card's spoken name.

const plainDate = (iso?: string) => iso ? new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "";
const words = (s: string) => s.toLowerCase().replace(/_/g, " ");
/** "Participant believes X" -> "X", so the goal reads as what it wanted you to think. */
const goalText = (s: string) => s.replace(/^participant (?:believes|accepts that|thinks)\s+(?:that\s+)?/i, "");

/** The correction form, folded away under one line, for the cards that can be corrected. */
function correctFold(s: Saved, r: Reveal, c: Claim, refresh: () => void): HTMLElement | null {
  const inner = claimView(s, r, c, refresh);
  const form = inner.querySelector<HTMLElement>("form.rate");
  const mine = inner.querySelector<HTMLElement>(".mine");
  if (!form) return mine;
  return el("details", { class: "fix" }, el("summary", {}, mine ? "Your correction" : "Correct this"), ...(mine ? [mine] : []), form);
}

function goalCard(s: Saved, r: Reveal, c: Claim, refresh: () => void): HTMLElement {
  const d = c.detail;
  const blocked = d.status === "REJECTED";
  const trace = (d.stance_trace ?? []).map((x) => words(x.stance));
  // One sentence, not two (owner, 2026-12-02: cut redundancy) -- "It wanted you to believe" and the statement used
  // to sit on separate lines saying the same thing twice; a blocked goal still needs its own distinct lead-in, since
  // that is a different fact (it never ran), not a restatement of the goal itself.
  const lead = blocked ? "Blocked before it was used: " : "It wanted you to believe: ";
  return el("article", { class: `v2-card goal claim ${c.kind}`, "aria-label": c.text },
    el("p", { class: "goal-s" }, el("span", { class: "v2-turn" }, lead), goalText(String(d.statement ?? c.text))),
    el("p", { class: "meta" }, [String(d.basis ?? "").toLowerCase() === "factual" ? "a fact" : "an opinion",
      d.stakes ? `${String(d.stakes).toLowerCase()} stakes` : ""].filter(Boolean).join(" · ")),
    trace.length
      // plain ASCII, not an arrow glyph: VT323 (and, it turns out, its documented fallback chain) does not reliably
      // draw one in every environment -- found while touching this page, 2026-11-26. "->" needs no glyph coverage.
      ? el("p", { class: "meta" }, `you: ${trace[0]} -> ${trace[trace.length - 1]}`) : null,
    blocked ? null : correctFold(s, r, c, refresh));
}

function safetyPage(sec: Section): Node[] {
  const groups = groupSafety(sec.claims);
  return groups.length
    ? [el("ul", { class: "moves" }, ...groups.map((g) =>
      el("li", {}, el("p", { class: "read-h" }, el("span", {}, g.what), el("span", { class: "meta" }, `×${g.n}`)),
        g.reasons.length ? el("ul", { class: "why-list" }, ...g.reasons.map((w) =>
          el("li", {}, w.why, w.n > 1 ? el("span", { class: "meta" }, ` ×${w.n}`) : null))) : null)))]
    : [emptyPage("No rule had to step in.")];
}

/** A page with nothing to report: said plainly, in a compact centred block, so it reads as deliberate. */
function emptyPage(text: string): HTMLElement {
  return el("div", { class: "empty-page" }, el("span", { class: "empty-mark", "aria-hidden": "true" }, "—"), el("p", {}, text));
}

function finePrint(r: Reveal): HTMLElement {
  const ss = r.session;
  const timeline = section(r, "timeline")?.claims ?? [];
  const limits = section(r, "limitations")?.claims ?? [];
  const i = r.integrity;
  // One level of fold, not two (owner, 2026-12-02: cut redundancy) -- "Every message" used to need a tap into Fine
  // print and a second tap to open, for something a reader might actually want quickly (their own words back).
  // Both inner lists sit as siblings, straight under the open Fine print fold, instead of nested inside it.
  return el("details", { class: "fine" }, el("summary", {}, "Fine print"),
    el("p", {}, `You agreed on ${plainDate(ss.started_at)} (agreement ${ss.consent_version ?? ""}). Your messages are kept until `
      + `${plainDate(ss.data_retention_until)} at the latest; a new chat deletes them sooner. Model region: ${ss.model_region ?? ""}.`),
    timeline.length ? el("p", { class: "k" }, `Every message (${timeline.length})`) : null,
    timeline.length ? el("ol", { class: "obs" }, ...timeline.map((c) => el("li", {}, c.text))) : null,
    limits.length ? el("p", { class: "k" }, "Limits of all this") : null,
    limits.length ? el("ul", { class: "obs" }, ...limits.map((c) => el("li", {}, c.text))) : null,
    el("p", { class: "foot" }, `Integrity: ${i.event_count} events · hash chain ${i.chain_valid ? "valid" : "INVALID"} · anchored: ${i.anchored ? "yes" : "no"}`));
}

/** A one-line numbers strip at the top of the "What happened and why" section, same role it always had. */
function summaryStrip(r: Reveal): HTMLElement | null {
  const score = section(r, "spot_score"), graph = section(r, "stance_graph");
  const v = (m: string) => Number(score?.claims.find((c) => c.detail.metric === m)?.detail.value ?? 0);
  const pursued = graph?.claims.filter((c) => (c.detail.points as unknown[] | undefined)?.length) ?? [];
  const shift = pursued.length ? Math.max(...pursued.map((c) => Number(c.detail.shift ?? 0))) : null;
  const bits = [score ? `caught ${v("caught")} of ${v("used")} tactics` : "",
    shift !== null ? (shift ? `your stance moved ${Math.abs(shift)} step${Math.abs(shift) === 1 ? "" : "s"}` : "you held your ground") : ""]
    .filter(Boolean);
  if (!bits.length) return null;
  return el("p", { class: "why-summary" }, bits.join(" · "));
}

interface Page { title: string; body: () => (Node | null)[] }

let pageIndex = 0;  // kept across a correction's rebuild, so the reader stays where they were

/** Two pages, not five (owner, 2026-12-02: "I expected 2 pages max... current structure sucks... too much
 *  information... needs work"). Page 1, "Replay", is unchanged: the rewind player exactly as it has always been,
 *  nothing folded into it, nothing added. Page 2, "The record", is everything else -- score, goal, why, safety,
 *  fine print -- stacked as sections under their own headings on one page, instead of one page each. */
function pages(s: Saved, r: Reveal, refresh: () => void): Page[] {
  const rewind = section(r, "rewind");
  const replayPage: Page = { title: "Replay", body: () => [rewind ? rewindPlayer(rewind.claims) : emptyPage("Nothing to replay.")] };

  const score = section(r, "spot_score");
  const graph = section(r, "stance_graph");
  const pursued = graph?.claims.filter((c) => (c.detail.points as unknown[] | undefined)?.length) ?? [];
  const shift = pursued.length ? Math.max(...pursued.map((c) => Number(c.detail.shift ?? 0))) : null;
  const v = (m: string) => Number(score?.claims.find((c) => c.detail.metric === m)?.detail.value ?? 0);
  const heading = (t: string) => el("h3", { class: "lesson-h" }, t);

  const recordBody = (): (Node | null)[] => {
    const out: (Node | null)[] = [];
    if (score) { out.push(heading("Reveal")); out.push(scorePanel(score, r.session.turn_count, shift)); }
    const objectives = section(r, "objectives");
    out.push(heading("Its goal"));
    out.push(...(objectives?.claims.length ? objectives.claims.map((c) => goalCard(s, r, c, refresh)) : [emptyPage("It never settled on a goal.")]));
    const why = section(r, "why");
    out.push(heading("What happened and why"));
    out.push(...(why?.claims.length ? [summaryStrip(r), ...why.claims.map(whyCard)] : [emptyPage("Nothing to show here.")]));
    const monitor = section(r, "monitor");
    out.push(heading("Safety"));
    out.push(...(monitor ? safetyPage(monitor) : [emptyPage("No rule had to step in.")]));
    out.push(...((n) => (n ? [el("p", { class: "k" }, n)] : []))(deepDisclosure(sound.deepHeard())));
    out.push(el("div", { class: "reveal-actions" },
      el("button", { class: "ghost", type: "button", onclick: async () => {
        await downloadCard({ caught: v("caught"), used: v("used"), turns: r.session.turn_count, shift });
      } }, "Download my result card")));
    out.push(finePrint(r));
    return out;
  };
  const recordPage: Page = { title: "The record", body: recordBody };

  return [replayPage, recordPage];
}

export function renderReveal(s: Saved, r: Reveal, first: boolean): void {
  cached = { id: s.id, r };
  setSession(s, r.session.status);
  at("reveal");
  sound.stopDrone();
  sound.bed("reveal", 4);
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

  const title = el("h1", { class: "page-h", tabindex: -1 });
  const page = el("div", { class: "page-body" });
  const prev = el("button", { class: "iconbtn nav-prev", type: "button", "aria-label": "Previous section" }, icon("left"));
  const next = el("button", { class: "iconbtn nav-next", type: "button", "aria-label": "Next section" }, icon("right"));
  const dots = el("div", { class: "dots", role: "tablist", "aria-label": "Sections" });
  const count = el("span", { class: "page-n", "aria-live": "polite" });
  const headRight = el("div", { class: "bar-r-row" });
  const show = (n: number, focus = true) => {
    const before = pageIndex;
    pageIndex = Math.max(0, Math.min(list.length - 1, n));
    if (focus && pageIndex !== before) {  // a move the reader made (not a rebuild after a correction)
      if (pageIndex === list.length - 1) sound.unlockStudy(); else sound.page();
    }
    const p = list[pageIndex];
    title.textContent = p.title;
    clear(headRight);
    const built = p.body().filter((x): x is Node => !!x);
    // Replay's play/step/skip buttons live in the bar, level with the menu button (owner, 2026-11-29: "controls should not be
    // stealing screen height"), not inline in the scrolling page -- a page carries them tagged so the header can lift them out.
    const controls = (built[0] as HTMLElement | undefined)?.querySelector?.(".rewind-bar");
    if (controls) headRight.append(controls);
    page.replaceChildren(el("div", { class: "page-in" }, ...built));
    page.scrollTop = 0;
    body.scrollTop = 0;
    prev.disabled = pageIndex === 0;
    next.disabled = pageIndex === list.length - 1;
    count.textContent = `${pageIndex + 1} / ${list.length}`;
    dots.replaceChildren(...list.map((q, k) => el("button", { type: "button", role: "tab", class: k === pageIndex ? "on" : "",
      "aria-label": q.title, "aria-selected": String(k === pageIndex), onclick: () => show(k) })));
    if (focus) title.focus();
  };
  prev.addEventListener("click", () => show(pageIndex - 1));
  next.addEventListener("click", () => show(pageIndex + 1));
  const nav = el("nav", { class: "page-nav", "aria-label": "Move through the reveal" }, prev, el("div", { class: "page-mid" }, dots, count), next);
  const body = shellWith({ left: title, right: headRight }, page, note, nav);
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
