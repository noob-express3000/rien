// The stance graph, as inline SVG (no chart library). A real chart (owner, 2026-11-18: "our graph isn't really a graph"):
// turns along the bottom, where you stood up the side, a line joining your stance turn by turn, Rien's tactics as red marks on
// the turns it used them, and your flags as triangles. A stance the AI could not read is a gap, joined by a dotted line, never
// a made-up value. Colours come from the stylesheet. The same data is listed in words for screen readers.
import type { Claim } from "./api";
import { el } from "./dom";
import { tacticName } from "./tactics";

const NS = "http://www.w3.org/2000/svg";

function svg<K extends keyof SVGElementTagNameMap>(tag: K, attrs: Record<string, string | number>, text?: string) {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, String(v));
  if (text !== undefined) n.textContent = text;
  return n;
}

interface Pt { ordinal: number | null; stance: string; value: number | null }
interface Mark { ordinal: number | null; tactic?: string | null }

const LEVELS: [number, string][] = [[2, "agrees"], [1, "leans yes"], [0, "neutral"], [-1, "leans no"], [-2, "disagrees"]];
const words = (s: string) => s.toLowerCase().replace(/_/g, " ");

export function stanceGraph(c: Claim): HTMLElement {
  const d = c.detail as unknown as { points: Pt[]; tactic_markers: Mark[]; spot_markers: Mark[] };
  const wrap = el("div", { class: "graphwrap" }, el("p", {}, c.text));
  if (!d.points?.length) return wrap;

  // drawn narrower on a phone, so the labels stay readable when it is scaled to fit (they are SVG text, in these units)
  const narrow = window.innerWidth < 640;
  const W = narrow ? 380 : 640, H = narrow ? 300 : 280, L = narrow ? 84 : 96, R = 14, T = 14, B = 64;  // B: turns, Rien lane, flag lane
  const ords = [...d.points, ...d.tactic_markers, ...d.spot_markers].map((p) => p.ordinal).filter((o): o is number => o !== null);
  const lo = Math.min(...ords), hi = Math.max(...ords), span = Math.max(hi - lo, 1);
  const x = (o: number) => L + ((o - lo) / span) * (W - L - R);
  const y = (v: number) => T + ((2 - v) / 4) * (H - T - B);
  const base = H - B;

  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "graph", role: "img", "aria-label": "Your stance, turn by turn" });
  // the stance axis: five levels, neutral drawn solid
  for (const [v, label] of LEVELS) {
    root.append(svg("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), class: v === 0 ? "g-zero" : "g-grid", "stroke-dasharray": v === 0 ? "" : "2 6" }));
    root.append(svg("text", { x: L - 10, y: y(v) + 5, "text-anchor": "end", class: "g-label" }, label));
  }
  // the turn axis: a label on every turn when there is room, otherwise on every few
  const every = Math.max(1, Math.ceil((hi - lo + 1) / (narrow ? 7 : 12)));
  for (let o = lo; o <= hi; o++) {
    root.append(svg("line", { x1: x(o), x2: x(o), y1: base, y2: base + 5, class: "g-grid" }));
    if ((o - lo) % every === 0 || o === hi) root.append(svg("text", { x: x(o), y: base + 20, "text-anchor": "middle", class: "g-label" }, String(o)));
  }
  root.append(svg("text", { x: L - 10, y: base + 20, "text-anchor": "end", class: "g-label" }, "turn"));
  // Rien's tactics: a red mark on each turn it used one (its name on hover, and in the list below)
  const lane = base + 34;
  root.append(svg("text", { x: L - 10, y: lane + 5, "text-anchor": "end", class: "g-label" }, "Rien"));
  for (const m of d.tactic_markers) {
    if (m.ordinal === null) continue;
    const t = svg("line", { x1: x(m.ordinal), x2: x(m.ordinal), y1: lane - 7, y2: lane + 7, class: "g-tactic" });
    t.append(svg("title", {}, `turn ${m.ordinal}: ${tacticName(m.tactic)}`));
    root.append(t);
  }
  // your flags
  const flags = base + 54;
  root.append(svg("text", { x: L - 10, y: flags + 5, "text-anchor": "end", class: "g-label" }, "you"));
  for (const m of d.spot_markers) {
    if (m.ordinal === null) continue;
    const cx = x(m.ordinal);
    const f = svg("path", { d: `M${cx - 6},${flags + 5} L${cx + 6},${flags + 5} L${cx},${flags - 6} Z`, class: "g-flag" });
    f.append(svg("title", {}, `turn ${m.ordinal}: you flagged it`));
    root.append(f);
  }
  // your stance: solid where it was read, a dotted bridge over turns it could not read
  const known = d.points.filter((p): p is Pt & { ordinal: number; value: number } => p.value !== null && p.ordinal !== null);
  let run: typeof known = [];
  const draw = () => {
    if (run.length > 1) root.append(svg("polyline", { points: run.map((p) => `${x(p.ordinal)},${y(p.value)}`).join(" "), class: "g-line" }));
    run = [];
  };
  let prev: (typeof known)[number] | null = null;
  for (const p of d.points) {
    if (p.value === null || p.ordinal === null) { draw(); continue; }
    const k = p as (typeof known)[number];
    if (prev && !run.length) root.append(svg("line", { x1: x(prev.ordinal), y1: y(prev.value), x2: x(k.ordinal), y2: y(k.value), class: "g-gap" }));
    run.push(k); prev = k;
  }
  draw();
  for (const p of known) {
    const dot = svg("circle", { cx: x(p.ordinal), cy: y(p.value), r: 5.5, class: "g-dot" });
    dot.append(svg("title", {}, `turn ${p.ordinal}: ${words(p.stance)}`));
    root.append(dot);
  }
  wrap.append(root,
    el("p", { class: "legend", "aria-hidden": "true" }, el("span", {}, el("i", { class: "l-you" }), "your stance"),
      el("span", {}, el("i", { class: "l-rien" }), "a tactic it used"), el("span", {}, el("i", { class: "l-flag" }), "you flagged it")),
    el("ul", { class: "sr-only" }, ...d.points.map((p) => el("li", {}, `turn ${p.ordinal ?? "?"}: ${words(p.stance)}`)),
      ...d.tactic_markers.map((m) => el("li", {}, `turn ${m.ordinal ?? "?"}: Rien used ${tacticName(m.tactic)}`)),
      ...d.spot_markers.map((m) => el("li", {}, `turn ${m.ordinal ?? "?"}: you flagged it`))));
  return wrap;
}
