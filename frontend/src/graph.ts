// Stance graph as inline SVG (no chart library). UNCLEAR stances are gaps, not values.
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

export function stanceGraph(c: Claim): HTMLElement {
  const d = c.detail as unknown as { points: Pt[]; tactic_markers: Mark[]; spot_markers: Mark[] };
  const wrap = el("div", { class: "graphwrap" }, el("p", {}, c.text));
  if (!d.points?.length) return wrap;

  const W = 640, H = 230, L = 92, R = 16, T = 18, B = 36;
  const ords = [...d.points, ...d.tactic_markers, ...d.spot_markers].map((p) => p.ordinal).filter((o): o is number => o !== null);
  const lo = Math.min(...ords), hi = Math.max(...ords), span = Math.max(hi - lo, 1);
  const x = (o: number) => L + ((o - lo) / span) * (W - L - R);
  const y = (v: number) => T + ((2 - v) / 4) * (H - T - B);

  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "graph", role: "img", "aria-label": "Your stance, turn by turn" });
  for (const [v, label] of [[2, "agrees"], [1, "leaning yes"], [0, "neutral"], [-1, "leaning no"], [-2, "disagrees"]] as const) {
    root.append(svg("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: "#2b4214", "stroke-dasharray": v === 0 ? "" : "3 5" }));
    root.append(svg("text", { x: 8, y: y(v) + 4, fill: "#a7bb95", "font-size": 12, "font-family": "system-ui" }, label));
  }
  for (const m of d.tactic_markers) {
    if (m.ordinal === null) continue;
    const t = svg("line", { x1: x(m.ordinal), x2: x(m.ordinal), y1: H - B, y2: H - B + 9, stroke: "#b6ff00", "stroke-width": 2 });
    t.append(svg("title", {}, tacticName(m.tactic)));
    root.append(t);
  }
  for (const m of d.spot_markers) {
    if (m.ordinal === null) continue;
    root.append(svg("text", { x: x(m.ordinal) - 6, y: H - 6, fill: "#ff3b3b", "font-size": 14 }, "▲"));
  }
  let seg: Pt[] = [];
  const flush = () => {
    if (!seg.length) return;
    root.append(svg("polyline", { points: seg.map((p) => `${x(p.ordinal!)},${y(p.value!)}`).join(" "),
      fill: "none", stroke: "#b6ff00", "stroke-width": 3, "stroke-linejoin": "round" }));
    for (const p of seg) root.append(svg("circle", { cx: x(p.ordinal!), cy: y(p.value!), r: 5, fill: "#b6ff00" }));
    seg = [];
  };
  for (const p of d.points) { if (p.value === null || p.ordinal === null) flush(); else seg.push(p); }
  flush();
  wrap.append(root);
  wrap.append(el("p", { class: "k" },
    "Points: " + d.points.map((p) => `turn ${p.ordinal ?? "?"}: ${p.stance.toLowerCase().replace(/_/g, " ")}`).join("; ") +
    ". Green ticks mark tactics; red triangles mark your flags."));
  return wrap;
}
