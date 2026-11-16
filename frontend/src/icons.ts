// Drawn shapes for the games. The retro font has no suit or hand glyphs (they render as empty boxes), so these are SVG.
// Built with createElementNS and fixed path data only: no markup strings, nothing from the network.

const NS = "http://www.w3.org/2000/svg";

function svg(viewBox: string, cls: string, ...paths: Array<Record<string, string>>): SVGSVGElement {
  const root = document.createElementNS(NS, "svg");
  root.setAttribute("viewBox", viewBox);
  root.setAttribute("class", cls);
  root.setAttribute("aria-hidden", "true");
  for (const attrs of paths) {
    const tag = attrs.tag ?? "path";
    const node = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) if (k !== "tag") node.setAttribute(k, v);
    root.append(node);
  }
  return root;
}

// spade, heart, diamond, club (the order RANKS/suits use in games.ts: S H D C)
const SUITS: Array<Array<Record<string, string>>> = [
  [{ d: "M50 6C38 26 10 40 10 62c0 14 12 24 25 24 6 0 11-3 13-6-1 6-4 11-10 14h24c-6-3-9-8-10-14 2 3 7 6 13 6 13 0 25-10 25-24C90 40 62 26 50 6z" }],
  [{ d: "M50 90C34 74 8 58 8 34 8 20 19 10 31 10c9 0 15 5 19 12 4-7 10-12 19-12 12 0 23 10 23 24 0 24-26 40-42 56z" }],
  [{ d: "M50 4 86 50 50 96 14 50z" }],
  [{ tag: "circle", cx: "50", cy: "28", r: "18" }, { tag: "circle", cx: "28", cy: "56", r: "18" }, { tag: "circle", cx: "72", cy: "56", r: "18" },
    { d: "M44 52h12l4 40H40z" }],
];

export function suit(s: number, cls = "suit-ico"): SVGSVGElement {
  return svg("0 0 100 100", cls, ...SUITS[s].map((p) => ({ fill: "currentColor", ...p })));
}

// rock (a fist-like blob), paper (a sheet), scissors (two blades and rings)
const HANDS: Array<Array<Record<string, string>>> = [
  [{ d: "M20 58c0-22 14-38 32-38s30 14 30 34c0 20-14 30-32 30S20 76 20 58z" },
    { d: "M34 44h34M30 58h40M34 72h30", fill: "none", stroke: "var(--bg)", "stroke-width": "4", "stroke-linecap": "round" }],
  [{ d: "M24 14h40l14 14v58H24z" }, { d: "M64 14v14h14", fill: "none", stroke: "var(--bg)", "stroke-width": "4" },
    { d: "M34 44h34M34 56h34M34 68h24", fill: "none", stroke: "var(--bg)", "stroke-width": "4", "stroke-linecap": "round" }],
  [{ d: "M48 52 84 14M52 52 16 14", fill: "none", stroke: "currentColor", "stroke-width": "9", "stroke-linecap": "round" },
    { tag: "circle", cx: "30", cy: "72", r: "13", fill: "none", stroke: "currentColor", "stroke-width": "8" },
    { tag: "circle", cx: "70", cy: "72", r: "13", fill: "none", stroke: "currentColor", "stroke-width": "8" },
    { d: "M40 64 50 52 60 64", fill: "none", stroke: "currentColor", "stroke-width": "8", "stroke-linejoin": "round" }],
];

export function hand(move: number, cls = "hand-ico"): SVGSVGElement {
  return svg("0 0 100 100", cls, ...HANDS[move].map((p) => ({ fill: "currentColor", ...p })));
}
